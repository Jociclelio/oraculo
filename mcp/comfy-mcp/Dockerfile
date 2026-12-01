# mcp-comfyui — MCP OFICIAL da Comfy-Org (comfy-mcp) para o Open WebUI
#
# comfy-mcp é stdio-only e é um wrapper fino sobre o comfy-cli (cada tool
# shella `comfy --where local --json ...`); o supergateway faz a ponte
# stdio → Streamable HTTP p/ o Open WebUI (mesmo padrão do mcp-memory).
#
# Adaptado ao stack oraculo:
#   - o ComfyUI real é o container `comfyui` (yanwk/comfyui-boot), cujo
#     núcleo escuta em 127.0.0.1:8189 MAS o alvo de TODA tool é o
#     gpu-shim em 127.0.0.1:8188 (regra 8 — liberação de VRAM do LLM);
#     COMFY_LOCAL_URL fixa isso explicitamente para o comfy-cli.
#   - o comfy-cli precisa de um "workspace" (comfy set-default); criamos
#     um mínimo no entrypoint e montamos output/input do ComfyUI real
#     nos mesmos caminhos, p/ fetch_outputs/stage acharem os arquivos.
#   - NÃO usamos launch/stop/restart/update do comfy-mcp: o ciclo de vida
#     do ComfyUI é do docker (container comfyui + pre-start.sh do shim).
FROM python:3.12-slim

# nodejs p/ o supergateway (ponte stdio → Streamable HTTP); git p/ os
# comandos de custom node do comfy-cli
RUN apt-get update \
 && apt-get install -y --no-install-recommends nodejs npm git \
 && rm -rf /var/lib/apt/lists/*

# comfy-mcp NÃO depende declarativamente do comfy-cli (deliberado — o
# binário que importa é o do PATH); instalamos os dois juntos, pinados.
# Piso do comfy-cli exigido em runtime pelo comfy-mcp: >= 1.14.0.
RUN pip install --no-cache-dir \
      "comfy-mcp==0.11.0" \
      "comfy-cli==1.29.0" \
 && npm install --global supergateway@4.1.0 \
 && npm cache clean --force

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh \
 && mkdir -p /workspace/ComfyUI/output /workspace/ComfyUI/input \
             /workspace/ComfyUI/models /workspace/ComfyUI/user \
 && chown -R 1000:1000 /workspace

# HOME=/data (bind ./data/comfy-mcp) — config do comfy-cli persiste lá
ENV HOME=/data

ENTRYPOINT ["/entrypoint.sh"]
