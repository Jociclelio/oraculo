# Engine do llama.cpp STOCK (ggml-org) VANILLA — build local do master,
# SEM patch nenhum. Existe para duas situações:
#
# 1. A imagem oficial ghcr.io/ggml-org/llama.cpp:full-cuda está ATRASADA em
#    relação ao master (ex.: em 2026-12-04 a :full-cuda era o build 12949 /
#    ee4671584 de 02/12 — um dia ANTES do merge do suporte Qwen4 #33626 em
#    03/12, e a build recusava o GGUF com "unknown pre-tokenizer type:
#    'qwen4'"). Quando um modelo novo exige master fresco, esta engine
#    entrega o llama.cpp padrão no commit exato.
# 2. A/B de features do master (ex.: --moe-cache-mib) sem o patch de
#    prompt disk cache da engine pdcache no caminho.
#
# Para suporte ao prompt disk cache (regra 9 do AGENTS.md), use a engine
# irmã ../llama.cpp-pdcache/ (mesmo pin + patch portado).
#
# Fonte: https://github.com/ggml-org/llama.cpp, commit PINADO. Criada em
# 2026-12-04 pinada em 59b716523 (master de 03/12 — suporte Qwen4 #33626).
FROM nvidia/cuda:13.4.2-devel-ubuntu24.04

ARG STOCK_REPO="https://github.com/ggml-org/llama.cpp"
ARG STOCK_COMMIT="59b716523f1ba73be12a9f0f51eb4c072b7fa523"
# Alvo: RTX 3060 (Ampere) — mesma arquitetura do build nativo de referência.
ARG CUDA_ARCH="86"

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      git cmake build-essential libcurl4-openssl-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /src

# Clone shallow do master com checkout forçado no commit pinado e verificação
# dura (o build falha se HEAD != commit pinado).
RUN git clone --depth 1 "${STOCK_REPO}" . \
 && git fetch --depth 1 origin "${STOCK_COMMIT}" \
 && git checkout --detach "${STOCK_COMMIT}" \
 && test "$(git rev-parse HEAD)" = "${STOCK_COMMIT}" \
 && echo "stock llama.cpp (vanilla) pinned at ${STOCK_COMMIT}"

# Build apenas do `llama-server`, Release, com CUDA para a arquitetura alvo.
# BUILD_SHARED_LIBS=OFF embute o ggml no binário (autossuficiente, sem RUNPATH
# dependente do diretório de build). Não requer GPU no build (arquitetura fixa).
# LLAMA_UI_HF_BUCKET inválido: a UI "latest" do bucket ggml-org não passa na
# validação do ui-assets.cmake (asset workbox[hash].js removido do bucket
# depois do build 12464) e o build morre em FATAL_ERROR. Com bucket inválido o
# download falha e o script segue o fallback OFICIAL ("building without an
# embedded UI") — irrelevante para serving por API (llama-swap), sem UI web.
RUN cmake -S . -B build \
      -DCMAKE_BUILD_TYPE=Release \
      -DGGML_CUDA=ON \
      -DCMAKE_CUDA_ARCHITECTURES="${CUDA_ARCH}" \
      -DBUILD_SHARED_LIBS=OFF \
      -DLLAMA_CURL=ON \
      -DLLAMA_UI_HF_BUCKET=invalid/sem-ui \
 && cmake --build build --config Release --target llama-server -j"$(nproc)" \
 && cp build/bin/llama-server /usr/local/bin/llama-server \
 && chmod +x /usr/local/bin/llama-server

# Sem ENTRYPOINT/CMD: `docker run <imagem> llama-server ...` resolve direto
# (mesmo comportamento da engine prismml; macros que a usam passam
# --entrypoint porque a base nvidia/cuda herda nvidia_entrypoint.sh).
WORKDIR /
