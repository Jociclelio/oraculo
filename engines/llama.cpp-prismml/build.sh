#!/usr/bin/env bash
# Build da engine Docker dedicada do fork PrismML do llama.cpp (Bonsai 2).
#
# REGRA DURA do fork (ver /home/jocic/bonsai-llm/AGENTS.md): NUNCA usar imagem
# stock para GGUFs Bonsai (PQ2_0/PTQ1_0) — kernels ternários + Hadamard são
# exclusivos do fork PrismML.
#
# Uso: ./engines/llama.cpp-prismml/build.sh [COMMIT]
#   Sem argumento: build no pin padrão (3f035ba66, tags latest + 3f035ba66).
#   Com argumento: build no commit informado, com tag <commit-curto> apenas
#   (NÃO reponta :latest — as entries existentes que usam latest, ex.
#   bonsai-9b, continuam no pin validado delas).
set -euo pipefail
cd "$(dirname "$0")"

# Deve espelhar o ARG PRISMML_COMMIT do Dockerfile (commit pinado, nunca HEAD).
PRISMML_COMMIT="3f035ba664f8f08c3d9432b6421f8f1a0da1f37a"
PRISMML_COMMIT_SHORT="3f035ba66"
IMAGE="llama.cpp-prismml"
TAGS=("-t" "${IMAGE}:latest" "-t" "${IMAGE}:${PRISMML_COMMIT_SHORT}")

# Pin alternativo (ex.: release prism-b12128-d7b2896 do Bonsai 2.5):
if [[ $# -ge 1 ]]; then
  PRISMML_COMMIT="$1"
  PRISMML_COMMIT_SHORT="${PRISMML_COMMIT:0:9}"
  TAGS=("-t" "${IMAGE}:${PRISMML_COMMIT_SHORT}")
fi

docker build \
  "${TAGS[@]}" \
  --build-arg PRISMML_COMMIT="${PRISMML_COMMIT}" \
  .

echo
echo "=== Imagens geradas ==="
docker images "${IMAGE}" --format 'table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}'

BUILT_TAG="${PRISMML_COMMIT_SHORT}"
echo
echo "=== Sanity check (sem GPU necessária para --version) ==="
docker run --rm "${IMAGE}:${BUILT_TAG}" llama-server --version
