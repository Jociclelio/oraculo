#!/bin/sh
# mcp-comfyui (comfy-mcp oficial) — ponte stdio → Streamable HTTP p/ o Open WebUI
set -e

# Workspace mínimo do comfy-cli (comfy set-default). O ComfyUI REAL roda no
# container `comfyui` — aqui só precisamos dos caminhos que o comfy-cli lê/
# escreve no disco: output/ e input/ são bind mounts do ComfyUI real.
mkdir -p /workspace/ComfyUI/output /workspace/ComfyUI/input \
         /workspace/ComfyUI/models /workspace/ComfyUI/user \
         /workspace/ComfyUI/comfy /workspace/ComfyUI/comfy_extras \
         /workspace/ComfyUI/comfy_api
touch /workspace/ComfyUI/main.py /workspace/ComfyUI/nodes.py
# ^ sentinelas: o comfy set-default exige >=4 dos markers "main.py comfy
# nodes.py comfy_extras comfy_api" p/ aceitar o path como workspace
# (workspace_manager._has_comfyui_markers). Arquivos VAZIOS de propósito:
# se alguém invocar launch/update no MCP, falha em vez de subir um ComfyUI
# fantasma dentro deste container (o ciclo de vida é do container comfyui).

# Registra o workspace (idempotente; config vai em $HOME=/data)
comfy set-default /workspace/ComfyUI \
  || echo "WARN: comfy set-default falhou — tools de disco (fetch_outputs, stage) podem não achar os caminhos"

# Templates PARAM_* frescos a cada start: o agente usa set_workflow_slot
# sobre a CÓPIA em /workspace/workflows (rw) — os originais em
# comfyui/mcp-workflows (bind :ro) ficam intocados.
mkdir -p /workspace/workflows /workspace/outputs
cp /workflows/*.json /workspace/workflows/ 2>/dev/null \
  || echo "WARN: sem templates em /workflows"

exec supergateway \
  --stdio comfy-mcp \
  --outputTransport streamableHttp \
  --stateful \
  --sessionTimeout 300000 \
  --host 127.0.0.1 \
  --port 8933 \
  --streamableHttpPath /mcp \
  --healthEndpoint /healthz
