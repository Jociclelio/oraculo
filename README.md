# Oráculo

Servidor local de LLMs com **llama-swap** (proxy multi-engine que gerencia
containers efêmeros de **llama.cpp** para inferência GPU) e interface
**Open WebUI**. Expondo:

- **API OpenAI-compatible** (proxy llama-swap) → porta `8081`
- **Open WebUI** → porta `8080`
- **Open Terminal** (execução agêntica) → porta `8000`
- **SearXNG** (busca web privada) → porta `8888`
- **OpenWa** (gateway WhatsApp + MCP) → porta `2785`
- **Playwright MCP** (navegador p/ o Open WebUI) → porta `8931`
- **Memory MCP** (grafo de conhecimento p/ Open WebUI + opencode) → porta `8932`
- **ComfyUI** (geração/edição de imagens, Qwen-Image 2.1 Turbo) → porta `8188`
- **9Router** (proxy de fallback cloud p/ LLMs free/API-key) → porta `20128`

---

## Serving — llama-swap (container do compose)

O antigo serviço Docker `llama-cpp` (container fixo + `models.ini`) foi
substituído pelo **[llama-swap](https://github.com/mostlygeek/llama-swap)**:
um proxy que escuta em `127.0.0.1:8081` e gerencia **um container Docker
efêmero por modelo** (`docker run --rm`, nome `ls-<Modelo>`). Desde
2026-11-16 ele mesmo roda como container do compose (imagem `docker:cli` +
Docker socket + `network_mode: host`), então **sobe sozinho com o PC**:

- **Swap automático**: pedir um modelo descarrega o anterior (só 1 carregado
  por vez — equivalente ao antigo `--models-max 1`);
- **Descarga por ociosidade**: `ttl: 300` s (substitui o `sleep-idle-seconds`);
  exceção: entries sem pdcache (bonsai/PrismML) ficam carregadas indefinidamente
  (`ttl: 0` — saem só por unload manual, swap ou liberação do gpu-shim);
- **Configuração por modelo**: entries em [`llama-swap/config.yaml`](llama-swap/config.yaml)
  (substitui o `models/models.ini`, agora histórico/desativado).

Três engines por baixo:

| Engine | Imagem | Uso |
|--------|--------|-----|
| llama.cpp **stock** | `ghcr.io/ggml-org/llama.cpp:full-cuda` | modelos clássicos (Qwen, LFM, Inkling) e o edge omni LFM3 |
| llama.cpp **fork PrismML** (dedicada) | `llama.cpp-prismml:latest` — build local em [`engines/llama.cpp-prismml/`](engines/llama.cpp-prismml/), commit pinado `84445367f` | GGUFs ternários **Bonsai 2** (27B e 9B) — regra **nunca stock** (kernels ternários + Hadamard são exclusivos do fork) |
| llama.cpp **fork bonsai-ada** (dedicada) | `llama.cpp-bonsai-ada:latest` — superset da PrismML (`engines/llama.cpp-bonsai-ada/`, commit `2cadbfb64`) | ex-`bonsai-27b-ada*` (KV tiered, MTP self-draft): **sem entry desde 2026-12-01** — os pesos do 27B não cabem em 8 GB; imagem mantida no disco |

> **Posicionamento: stack para 1 usuário por vez.** Todas as entries usam
> `-np 1`; entradas paralelas (`np>1`) só como exceção pontual para modelos
> pequenos (exemplo comentado no fim do `llama-swap/config.yaml`).

> **Meta de performance**: prefill/decode razoável com **contexto ≥ 128k**
> (padrão em todas as entries desde 2026-10-15, com KV quantizado —
> `-ctk q4_0 -ctv q4_0` desde 2026-10-27; q5_1 antes). Medido no Bonsai
> PTQ1_0 @ ctx 65536
> (mmproj carregado, RTX 3060 12 GB): prefill ≈ **540 tok/s**,
> decode ≈ **24,5 tok/s**, VRAM **9146 MiB** no processo / **10657 MiB**
> total na GPU — sem OOM. **Na placa atual (3060 Ti 8 GB, 2026-12-01)** o
> piso é ~6 GiB de processo: o Bonsai **9B** faz 124-141 tok/s de decode com
> 4,3 GiB e o Flash-Next/Qwen3.6 rodam com todos os experts na RAM —
> ver a tabela de modelos no `AGENTS.md`.

---

## Requisitos

### Hardware

| Componente | Mínimo | Recomendado | Testado |
|------------|--------|-------------|---------|
| **GPU** | NVIDIA com 8 GB VRAM | NVIDIA com 24+ GB VRAM | NVIDIA RTX 3060 Ti (8 GB) |
| **RAM** | 18 GB | 34 GB+ | 64 GB |
| **Disco** | 50 GB livre | 100 GB+ | — |

> **Orçamento real desta instalação: ~6 GiB de VRAM para o processo do modelo**
> (o desktop ocupa ~1,1 GiB e o driver ~0,3 GiB dos 8 GiB). Densos de 9-12B em
> Q4 (pesos 5,0-6,4 GiB) **não cabem** — o zoo atual é de MoE com experts na RAM
> (Qwen3.6, LFM2.5, Flash-Next, Inkling), ternário (Bonsai 9B) e um edge 2B omni.
> MoE ganha muito com VRAM extra, mas o que manda aqui é RAM (page cache dos
> experts) + banda.

### Software

- **Docker** e **Docker Compose** instalados
- **NVIDIA Container Toolkit** configurado para suporte a GPU
- **Git** (para clonar o repositório)
- **llama-swap** — binário de release instalado por `./llama-swap/install.sh`
  (baixa a última release para `bin/`; o `manage.sh` exige `bin/llama-swap`)

---

## Instalação

### 1. Clonar o repositório

```bash
git clone <url-do-repo>
cd oraculo
```

### 2. Verificar Docker e GPU

```bash
# Verificar Docker
docker --version
docker compose version

# Verificar acesso à GPU
docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi
```

### 3. Baixar modelos

Coloque os arquivos `.gguf` nos respectivos diretórios (guia completo em
[`models/MODELS_INSTALL.md`](models/MODELS_INSTALL.md) — os dirs atuais são
exatamente os referenciados pelas entries do `config.yaml`):

```
models/
├── LFM2.5-24B-A2B-GGUF/                       # 14 GB  (entry base + Uncensored)
├── LFM2.5-24B-A2B-Uncensored-LoRA/            # 24 MB  LoRA rank-1
├── LFM3-Omni-2B-GGUF/                         # 1,3 GB (Q4_K_M + mmproj)
├── Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive/  # 21 GB (+ mmproj f16)
├── Qwen3.8-Flash-Next-GSQ-RCO-GGUF/           # 107 GB (Q2_0 e IQ3_XXS + mmproj)
├── Qwen3.8-Flash-Next-Uncensored-LoRA/        # 304 MB LoRA
├── Inkling-2-Mini-GGUF/                       # 18 GB  (+ mmproj + LoRA)
├── Ternary-Bonsai-2-9B-gguf/                  # 2,5 GB (+ mmproj Q8_0)
├── Ternary-Bonsai-2-9B-Uncensored-LoRA/       # 3,2 MB
├── comfyui/                                   # 119 GB (symlink p/ XRAYLAB)
└── (os modelos removidos em 2026-12-01 foram apagados: Gemma4-12B, MiMo 9B,
    Ornith 9B, LFM IQ2_M e os ternários 27B — ~39 GB; recriar os dirs ao
    reinstalar, ver MODELS_INSTALL.md)
```

### 4. Instalar o llama-swap (binário)

```bash
./llama-swap/install.sh    # baixa a última release para bin/llama-swap
```

### 5. Iniciar os serviços

```bash
# Sobe TUDO: llama-swap (container do proxy de serving, porta 8081) +
# serviços auxiliares (Open WebUI, Open Terminal, SearXNG, ComfyUI, MCPs,
# OpenWa) via docker compose
./manage.sh start
```

> **Depois da primeira subida não é mais preciso rodar isto no boot**: todos
> os serviços, incluindo o llama-swap, têm `restart: always/unless-stopped` e
> o `docker.service` está enabled — o stack inteiro volta sozinho ao ligar o
> PC. `./manage.sh start` só serve depois de um `stop` manual.

### 6. Verificar que está rodando

```bash
# Status: llama-swap (container) + docker compose ps
./manage.sh status

# Testar API (lista as entries do config.yaml)
curl http://localhost:8081/v1/models

# Acessar Open WebUI
# Abrir http://localhost:8080 no navegador
```

---

## Estrutura do repositório

Tudo relacionado ao oraculo vive dentro da pasta do repo (sem dependência de
volumes nomeados do Docker nem de pastas espalhadas no sistema):

```
oraculo/
├── data/                 # ESTADO dos serviços (gitignored — backupar, não versionar)
│   ├── open-webui/       #   webui.db (config/usuários/chats), uploads, RAG
│   ├── open-terminal/    #   workspace do agente
│   ├── openwa/           #   DB + sessões WhatsApp + .api-key
│   ├── 9router/          #   providers/contas
│   ├── comfyui/          #   caches hf/torch (re-baixáveis)
│   ├── hermes/           #   HERMES_HOME (memória, skills, sessões, config.yaml)
│   └── searxng/          #   settings.yml (secret_key)
├── models/               # GGUFs (re-baixáveis — ver MODELS_INSTALL.md)
├── engines/              # builds das engines dedicadas (prismml, ada, pdcache)
├── llama-swap/           # config.yaml (fonte da verdade) + entrypoint.sh do container
├── logs/  mcp-data/  comfyui/  bin/
├── manage.sh  docker-compose.yml  .env
└── AGENTS.md  README.md  DOCKER.md
```

**O que é insubstituível vs. re-baixável:**

| Pasta | Conteúdo | Se perder |
|-------|----------|-----------|
| `data/` | estado real (banco, chats, sessões) | **insubstituível** — incluir no backup |
| `models/` | GGUFs | re-baixável do Hugging Face |
| `engines/` | infra de build | re-construível (`build.sh`/Dockerfile pinados) |
| `logs/`, caches | runtime | dispensável |

> **Gotcha do `webui.db`**: variáveis como `WEBSEARCH_ENGINE`,
> `TERMINAL_SERVER_CONNECTIONS` e conexões MCP são persistidas no banco na
> primeira inicialização — depois disso **o banco vence o env**. Mudanças de
> integração = editar a UI admin ou o `data/open-webui/webui.db`, não o compose.

---

## Decisões de Projeto

### Hardware compartilhado — autonomia sob demanda

O Oráculo roda na **mesma GPU que a máquina de uso pessoal** (RTX 3060 Ti 8 GB, que já divide VRAM com o display/Wayland — o desktop consome ~1,1 GiB, sobrando ~6,7 GiB para o modelo). Por isso, o design é deliberadamente **request-driven, não autônomo**:

- **Nenhum agente roda sozinho em background enquanto o PC está em uso** — o design continua request-driven. A **única exceção** é o Hermes Agent (Nous Research), container `hermes` sob o porteiro `bin/hermes-gate.sh`: ele **só acorda com a tela bloqueada** (hyprlock) e sem jogo na GPU, e **para imediatamente** quando o humano volta — mesmo estado "jogo rodando → VRAM livre" que o gpu-shim e o sleep de 180 s do llama-swap já garantem no resto do stack (detalhes em `DOCKER.md` → seção hermes)
- **O humano está sempre no loop**: modelos só carregam quando há requisição e são **descarregados após 5 min de ociosidade** (`ttl: 300` no llama-swap), devolvendo a VRAM
- Sistemas de automação (n8n) foram testados e removidos do stack por esse motivo

> **Tradeoff consciente**: autonomia total (agents 24/7, pipelines agendados) exige um substrato dedicado. Com uma máquina dedicada a inferência no futuro, workflows autônomos passam a fazer sentido — até lá, o controle fica com o usuário.

### Single-user — paralelismo só como exceção

O stack é dimensionado para **1 usuário por vez**: cada entry sobe com
`-np 1` e o swap mantém um único modelo carregado. `np>1` existe no config
apenas como exemplo comentado, para modelos pequenos — dobrar slots exige
dobrar KV cache/VRAM, o que a RTX 3060 Ti (8 GB, ~6 GiB de orçamento)
não comporta em **nenhum** modelo do zoo atual.

---

## Uso

### Chat com curl

```bash
curl http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3.6_35B_Code",
    "messages": [{"role": "user", "content": "Olá, como você está?"}],
    "temperature": 0.7
  }'
```

### Chat com Python

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8081/v1",
    api_key="llama-cpp-local"
)

response = client.chat.completions.create(
    model="Qwen3.6_35B_Code",
    messages=[{"role": "user", "content": "Explique o que é um transformer"}],
    temperature=0.7
)

print(response.choices[0].message.content)
```

### Trocar de modelo

Automático: basta apontar o request para outro `model` — o llama-swap
descarrega o modelo anterior e sobe o novo (container efêmero). Não há mais
`load_model`/`unload_model` nem edição de `models.ini`; os parâmetros de cada
modelo vivem em [`llama-swap/config.yaml`](llama-swap/config.yaml).

---

## Open WebUI

Interface web para interagir com os modelos via navegador.

| Item | Valor |
|------|-------|
| **URL** | `http://localhost:8080` |
| **Container** | `open-webui` |
| **Porta** | `8080` (modo host) |

> O Open WebUI está pré-configurado para conectar ao proxy llama-swap na porta 8081 e usar o SearXNG como busca web.

## Open Terminal

Substrato de execução para o agente do Open WebUI: shell, filesystem e execução de código em container isolado.

| Item | Valor |
|------|-------|
| **API** | `http://localhost:8000` |
| **Container** | `open-terminal` |
| **Conexão** | Pré-configurada como "Oraculo Terminal" (via `TERMINAL_SERVER_CONNECTIONS`) |

Uso no chat: clicar no ícone de nuvem (☁) no input e selecionar **Oraculo Terminal**. Requer modelo com *Function Calling = Native*. Detalhes em [`DOCKER.md`](DOCKER.md).

## SearXNG

Metabuscador privado usado como motor de busca web do Open WebUI (web search sem API paga).

```bash
# Testar busca via JSON
curl "http://localhost:8888/search?q=teste&format=json"
```

## OpenWa (WhatsApp)

Gateway WhatsApp com MCP Streamable HTTP em `http://localhost:2785/mcp`. A API key é gerada na primeira inicialização e fica em `data/openwa/.api-key` (host) / `/app/data/.api-key` (container):

```bash
cat data/openwa/.api-key
# ou: docker exec openwa cat /app/data/.api-key
```

Já conectado ao Open WebUI como **tool server MCP**. Para usar no opencode/pi, adicionar como MCP streamable-http com header `X-API-Key`.

## 9Router (fallback cloud)

Proxy de roteamento para **providers cloud de LLM** — camada opcional e
complementar ao serving local (llama-swap, que é a prioridade). Agrega 40+
providers atrás de um endpoint OpenAI-compatible único, com fallback
automático: `http://localhost:20128/v1` (dashboard em
`http://localhost:20128/dashboard`, senha = `INITIAL_PASSWORD` do `.env`).

- **Free tiers**: OpenCode Free (**bloqueado na origem** — `403 FreeTierError`
  fora do cliente OpenCode) e Kiro (~50 créditos/mês, OAuth interativo).
- **API-key**: OpenRouter, Gemini, Groq, NVIDIA NIM, GLM, MiniMax… — conectar
  em *Dashboard → Providers*. Ativo: **Gemini** (key do pi, free tier,
  validado e2e). Detalhes e estado dos providers: [`DOCKER.md`](DOCKER.md).
- **Uso**: apontar o Open WebUI (Admin > Connections > OpenAI API) ou o opencode para `http://localhost:20128/v1` com a API key gerada no dashboard; modelos com prefixo do provider (ex.: `oc/...`, `kr/...`).

> **Posicionamento**: conveniência, NÃO infraestrutura — os modelos "free"
> mudam/desaparecem sem aviso; o serving local continua sendo o caminho
> primário. Prompts que passarem por ele saem da rede local para os
> providers cloud. Detalhes em [`DOCKER.md`](DOCKER.md).

---

## MCP no Open WebUI

O Open WebUI aceita MCP **só via Streamable HTTP**, então os servidores stdio
rodam como serviços do compose atrás de uma ponte HTTP. Quatro conexões
registradas (Admin > Integrations > External Tool Servers; ficam no `webui.db`,
que tem precedência sobre o env):

| Ferramenta | URL | Para que serve |
|-----------|-----|----------------|
| `context7` | `https://mcp.context7.com/mcp` | documentação atualizada de libs/APIs |
| `playwright` | `http://localhost:8931/mcp` | navegador real: abrir, clicar, preencher, screenshot |
| `memory` | `http://localhost:8932/mcp` | grafo de conhecimento persistente (compartilhado com o opencode via `mcp-data/memory.json`) |
| `comfyui` | `http://localhost:8933/mcp` | geração/edição de imagens (Qwen-Image 2.1 Turbo; substituiu a integração nativa ComfyUI em 2026-11-09) |
| `openwa` | `http://localhost:2785/mcp` | WhatsApp (ver acima) |

No chat, ativar a ferramenta no seletor de ferramentas. Detalhes e gotchas:
`DOCKER.md`.

---

## Geração de imagens (ComfyUI)

Serviço `comfyui` (porta `8188`) roda o **Qwen-Image 2.1 Turbo** (7B DiT
int8_convrot, 8 passos, CFG 1) para geração e edição de imagens, integrado ao
Open WebUI (engine `comfyui`, já configurada no `webui.db`).

No chat do Open WebUI: ativar **Imagem** no menu de integrações do campo de
mensagem e pedir a imagem; para editar, anexar a imagem e descrever a
mudança. A UI nativa do ComfyUI fica em `http://localhost:8188`.

**VRAM compartilhada, liberação automática nos dois sentidos**: ao pedir
uma imagem com um LLM carregado, o gpu-shim (na frente do ComfyUI) avalia a
VRAM e descarrega o llama-swap (`GET /unload`) antes de gerar; ao terminar,
o ComfyUI devolve a VRAM (`--disable-smart-memory`; sobram 100-220 MiB de
contexto CUDA) e o próximo chat recarrega o LLM sozinho.

Liberação manual: `./manage.sh unload` (só o LLM) ou `./manage.sh unload
--hard` (para também o ComfyUI e zera os ~150 MiB de contexto CUDA).
`./manage.sh vram` mostra o mapa: total/usado/livre + todos os processos da
GPU. **Nunca dá para chegar a 8 GiB**: o desktop (Hyprland + browsers +
steam + terminais + easyeffects, ~1,0-1,2 GiB) só sai parando a sessão
gráfica (`systemctl isolate multi-user.target`) e o driver reserva ~320 MiB
permanentes — teto medido: ~6,7-6,9 GiB livres com o desktop ativo e
~7,6 GiB headless. Medições de 2026-12-01 (8192 MiB totais): ComfyUI
contexto CUDA 104-220, desktop ~1,0-1,2 GiB, **6712 MiB livres idle**.
**Geração de imagem segue funcionando** (medido 2026-12-01): o ComfyUI atual
stageia o DiT int8 entre RAM↔VRAM (dynamic VRAM loading), pico 7,6 GiB
@1024×1024, **~40-50 s por imagem** (8 passos; a difusão em si é ~5 s). O
`FREE_THRESHOLD_MIB` do gpu-shim foi corrigido de 8192 para 6400 — o valor
antigo era inalcançável num total de 8192 MiB e descarregava o LLM em toda
geração.

Detalhes (modelos, workflows, mapeamento de nós): `DOCKER.md` e
`models/MODELS_INSTALL.md`.

---

## Gerenciamento

| Comando | Descrição |
|---------|-----------|
| `./manage.sh start` | Iniciar TUDO: `docker compose up -d` (llama-swap + serviços auxiliares) |
| `./manage.sh stop` | Desligar TUDO: para o container llama-swap + os auxiliares e remove containers de modelo `ls-*` (sem isso eles viram órfãos retendo VRAM) |
| `./manage.sh restart` | Parar e iniciar novamente (tudo) |
| `./manage.sh status` | llama-swap + `docker compose ps` |
| `./manage.sh swap {start\|stop\|restart}` | Só o llama-swap (não toca no compose) |
| `./manage.sh services {start\|stop}` | Só os serviços auxiliares (compose) |
| `./manage.sh logs` | Logs do proxy llama-swap em tempo real (`docker logs -f llama-swap`) |
| `docker logs ls-<Modelo>` | Logs do container do modelo carregado no momento |
| `docker logs open-webui` | Ver logs do open-webui |
| `./manage.sh unload` | Descarregar modelos `ls-*` (libera VRAM p/ ComfyUI) |
| `./manage.sh unload --hard` | + parar o ComfyUI (zera o contexto CUDA ~104-220 MiB); religar com `docker start comfyui` |
| `./manage.sh vram` | Mapa da VRAM: total/usado/livre + todos os processos da GPU (compute + gráficos) |
| `./manage.sh models [--json]` | Descoberta automática de modelos: escaneia `models/` + Strata-data e cruza com o config (entries vivas/quebradas, qual entry usa cada GGUF, órfãos sem entry) |
| `./manage.sh sync-opencode` | Regenera os modelos do oraculo no seletor do OpenCode (provider `vllm` em `~/.config/opencode/opencode.json` ← config.yaml; roda sozinho em todo `start`/`restart`; o OpenCode recarrega o seletor sem restart) |
| `watch -n 2 ./bin/dashboard.sh` | Dashboard de terminal: modelo ativo, prefill/decode (último request), VRAM da GPU |

O `bin/dashboard.sh` é one-shot (sem dependências além de `docker`,
`nvidia-smi`, `awk`/`sed`): lê o container `ls-*` ativo, o contexto do
entry direto do `config.yaml`, as últimas taxas medidas pelo llama-server
(linhas `slot print_timing` do `docker logs`) e a VRAM total da GPU
(inclui desktop/jogos — GPU compartilhada). Indica idle quando nada está
carregado (ttl de 5 min). Também funciona sem `watch`, para consulta única.

---

## Modelos Disponíveis

Fonte de verdade: [`llama-swap/config.yaml`](llama-swap/config.yaml) —
**15 entries** (2026-12-05: 10 stock/pdcache + 3 Strata + 2 PrismML).

Medições feitas **nesta máquina** (RTX 3060 Ti 8 GB), por carga real no
serving (request de ~1,6-2k tokens, `nvidia-smi` amostrado a 1 Hz, desktop
ativo ~1,1 GiB). "Processo" = VRAM do container do modelo (sem o desktop);
o orçamento vigente é **~6 GiB de processo**. Os números da 3060 12 GB estão
no histórico do git/`AGENTS.md`.

| Entry | Ctx | Decode | Prefill @2k | Processo | Categorias | Notas |
|-------|-----|--------|-------------|----------|------------|-------|
| Qwen3.6_35B_A3B_Hauhau_Aggressive | 131072 | ~44 t/s | ~1300 t/s | 5804 MiB | SmallMoE + Uncensored | multimodal; `-ncmoe 37 -ub 1536`; sem MTP |
| LFM2.5_24B_A2B | 131072 | ~47-53 t/s | ~2230-2650 t/s | 5958 MiB | SmallMoE | raciocínio agêntico; ncmoe 99 + moe-cache 3584; temp 0.1/top-k 50/rep 1.05 |
| LFM2.5_24B_A2B_Uncensored | 131072 | ~41 t/s | ~2160 t/s | ~5960 MiB | SmallMoE + Uncensored | MESMA receita + LoRA AtomicChat rank-1 (24 MB) |
| LFM2.5_24B_A2B_2G | 131072 | ~40 t/s | ~690 t/s | 1822 MiB | SmallMoE | receita p/ **PC externo de 2 GB** (`-ncmoe 40 -ub 256`); janela 131k inteira |
| Strata_Q2_0 | 131072 | **~69 t/s** | ~815 t/s | ~6,0 GiB | SmallMoE | Flash-Next BASE Q2_0 na engine Strata; `--vision cpu`; o mais rápido do zoo |
| Strata_IQ3_XXS | 131072 | ~57 t/s | ~717 t/s | ~6,4 GiB | SmallMoE | Flash-Next BASE IQ3_XXS no Strata (sem visão); entry mais apertada em VRAM |
| Strata_Qwen4_35B_A3B | 131072 | **~56-58 t/s** | **~1780 t/s** | ~6,5 GiB | SmallMoE | Qwen4-35B-A3B na engine q4_lite (Strata 0.2.28); prefill 1,6-1,8k t/s **sem degradação até 127k**; o Qwen4 rápido |
| Qwen4_35B_A3B | 131072 | ~40-44 t/s | ~760 t/s | ~6,45 GiB | SmallMoE | o mesmo Qwen4 no llama.cpp (pdcache); caminho p/ pdcache, visão futura e LoRA |
| Qwen3.8_Flash_Next_IQ2_0_Uncensored | 131072 | ~14 t/s | ~320 t/s | 5564 MiB | SmallMoE + Uncensored | Flash-Next Q2_0 + LoRA AtomicChat (318 MB); `-ncmoe 49 -ub 1024` |
| Qwen3.8_Flash_Next_IQ3_XXS_Uncensored | 131072 | ~13 t/s | ~245 t/s | 6050 MiB | SmallMoE + Uncensored | mesma receita na IQ3_XXS (`-ub 512`); mais lento, mais qualidade |
| Inkling2_Mini | 131072 | ~12 t/s | ~68 t/s | 5086 MiB | SmallMoE | looped MoE 26,4B/3,4B ativos; visão nativa; `-ub 28`; moe-cache 1024 |
| Inkling2_Mini_Uncensored | 131072 | ~10 t/s | ~65 t/s | ~5,1 GiB | SmallMoE + Uncensored | MESMA receita + LoRA AtomicChat rank-1 (43,8 MB) |
| bonsai-9b | 131072 | **~124-141 t/s** | ~2010-2160 t/s | ~4,3 GiB | SuperCompressed | PTQ1_0 ternário; KV **q4_0** @131k; visão validada |
| bonsai-9b-uncensored | 131072 | ~132 t/s | ~2110 t/s | ~4,4 GiB | SuperCompressed + Uncensored | LoRA AtomicChat rank-1 (3,2 MB); thinking pesado |
| LFM3_Omni_2B | 131072 | **~239 t/s** | ~7830 t/s | ~1,2 GiB | Edge | omni-modal 2B (texto+imagem+vídeo+áudio); a menor pegada do zoo |

> **Removidos em 2026-12-01** (troca de placa 12 GB → 8 GB; GGUFs apagados no
> mesmo dia — ~39 GB liberados; receitas no git): `Gemma4_12B`, `Ornith1.5_9B`, `MiMo2.6_9B` (densos
> de 9-12B: pesos 4956-6390 MiB + KV não fecham 6 GiB), `bonsai-27b-ada*` e
> `bonsai-2.5-27b*` (ternários 27B: pesos 5668-5826 MiB + KV > orçamento) e
> `LFM2.5_24B_A2B_IQ2_M` (100% GPU, pedia 7178 MiB no buffer CUDA0).
> Justificativas linha a linha no `AGENTS.md`.

> Podados em 2026-10-30 a pedido do owner (~156 GB liberados): batch
> qwen3_5_moe (Sage-A1.5/Apodex/Nex-N2.5/BigBang), Nemotron-3.5-Bolt-74B,
> Flint Heretic, Qwen3.5-9B HauhauCS, LFM3-1.7B, MiniCPM-V 4.7 1B e
> bonsai-27b (entry PrismML — serving do 27B na ada). Re-instaláveis via
> [`models/MODELS_INSTALL.md`](models/MODELS_INSTALL.md).

### Categorias

Por **modelo** (não por entry); um modelo pode ter mais de uma categoria.
Detalhes e justificativas em [`AGENTS.md`](AGENTS.md#categorias-de-modelos-por-modelo-não-por-entry).

- **SmallMoE** (MoE com offload de experts p/ RAM): LFM2.5-24B-A2B,
  Qwen3.6-35B Hauhau, Qwen3.8-Flash-Next (Strata nas base, llama.cpp nas
  uncensored), Qwen4-35B-A3B (Strata = caminho rápido, llama.cpp =
  pdcache/visão/LoRA), Inkling-2-Mini (Sage/Apodex/Nex/BigBang/Nemotron/Xing
  removidos — ver AGENTS.md; Raon-1 mini bloqueado: sem suporte no
  llama.cpp; K2-Horizon removido: contexto máx. 40k < floor 128k)
- **Tiny** (cabem 100% na VRAM em ~4-bit): **vazia desde 2026-12-01** —
  nenhum denso de 9-12B em Q4 cabe em ~6 GiB. Gemma4-12B, Ornith-1.5-9B e
  MiMo-V2.6-9B foram removidos com a troca de placa.
- **SuperCompressed** (sub-Q4_K_M e 100% VRAM): Bonsai 2 9B (PTQ1_0
  ternário, 4,3 GiB — base e Uncensored). Os 27B ternários (bonso 2 e 2.5)
  e a variante IQ2_M da LFM foram removidos em 2026-12-01.
- **Uncensored**: Qwen3.6-35B Hauhau, LFM2.5-24B Uncensored,
  Qwen3.8-Flash-Next Uncensored (Q2_0 e IQ3_XXS), Inkling-2-Mini
  Uncensored, Bonsai 9B Uncensored

### IZ — Índice Zoo (métrica de desempenho, 0-100+)

Nota de desempenho que combina decode e ingestão da janela pelo **elo mais
fraco** (`min` dos fatores): um modelo é tão usável quanto o pior dos dois.
Cada fator vira uma nota 0-1+ por interpolação piecewise com 3 âncoras de
usabilidade, e a IZ extrapola acima do "excelente" (notas >100 = superior).
⚠️ Tabela abaixo é o **snapshot 2026-10-27** — inclui modelos já podados do
zoo (só valores de referência; a lista atual está na tabela de cima):

| Ancoragem | Decode | Tempo p/ ler a janela toda |
|---|---|---|
| **Não usável** | 25 t/s | 320 s (~3 min) |
| **Confortável** | 50 t/s | 128 s |
| **Excelente (IZ = 100)** | 100 t/s | 32 s (⇔ 4096 t/s @128k) |

```
D(d):  d≤25 → 0,25·(d/25)   |  25-50 → 0,25+0,5·(d-25)/25
       50-100 → 0,75+0,25·(d-50)/50   |  d>100 → 1,0+(d-100)/100
P(t):  t≥320 → 0,25·(320/t) |  128-320 → 0,75-0,5·(t-128)/192
       32-128 → 0,75+0,25·(128-t)/96   |  t<32 → 1,0+(32-t)/32
t_janela = ctx_tokens ÷ prefill_tps  (janela PRÓPRIA do modelo)
IZ = 100 × min(D, P)
```

Propriedades: **IZ ≥ 75 ⇔ decode ≥ 50 t/s E ingestão ≤ 128 s** (confortável
nos dois); **IZ ≥ 100 ⇔ decode ≥ 100 t/s E ingestão ≤ 32 s**; qualquer fator
na zona não-usável derruba a nota para <25 — o outro fator não salva.

| # | Entry | Decode | t p/ ler a janela | **IZ** | O que limita |
|---|---|---|---|---|---|
| 1 | LFM3_Omni_2B | 239 t/s | 16,7 s | **148,0** | — (2B omni, sobra tudo) |
| 2 | bonsai-9b | 141 t/s | 60,6 s | **131,0** | prefill |
| 3 | bonsai-9b-uncensored | 132 t/s | 62,1 s | **121,7** | prefill |
| 4 | LFM2.5_24B_A2B | 53 t/s | 58,8 s | **71,2** | decode |
| 5 | Strata_Q2_0 | 69 t/s | 160,8 s | **56,1** | ingestão da janela |
| 6 | LFM2.5_24B_A2B_Uncensored | 41 t/s | 60,8 s | **53,1** | decode |
| 7 | Qwen3.6_35B_A3B_Hauhau_Aggressive | 45 t/s | 103,1 s | **52,8** | decode |
| 8 | Strata_IQ3_XXS | 57 t/s | 182,8 s | **47,5** | ingestão da janela |
| 9 | LFM2.5_24B_A2B_2G | 40 t/s | 190,8 s | **32,3** | prefill (receita de 2 GB) |
| 10 | Qwen3.8_Flash_Next_IQ2_0_Uncensored | 14 t/s | 398 s | **3,0** | **não usável** (decode < 25) |
| 11 | Qwen3.8_Flash_Next_IQ3_XXS_Uncensored | 13 t/s | 524 s | **2,0** | **não usável** |
| 12 | Inkling2_Mini | 12 t/s | 1928 s | **0,5** | **não usável** (prefill ~68 t/s) |
| 13 | Inkling2_Mini_Uncensored | 10 t/s | 2007 s | **0,4** | **não usável** |

> O IZ depende do prefill: com 8 GiB os MoE têm TODOS os experts na RAM, e o
> ubatch pequeno (exigido pelo compute buffer) derruba o prefill — daí
> Inkling e as Flash-Next uncensored ficarem abaixo do uso conversacional de
> janela cheia. Elas continuam no zoo pelas capacidades (uncensored do
> Flash-Next, visão do Inkling), não pela velocidade.

> Calculada com os números pós-unlock da tabela acima (prefill @2k —
> otimista: híbridos degradam com o contexto; as curvas reais estão em
> [`benchmarks/`](benchmarks/)). Ordenada por IZ.

> **Contexto e KV**: entry SEM sufixo = **128k** (floor, `-c 131072`),
> viabilizado pelo KV cache quantizado `-ctk q4_0 -ctv q4_0` (tipo ÚNICO —
> K/V misto quebra os híbridos GDN, ver AGENTS.md regra 10; default q4_0
> desde 2026-10-27 — o q5_1 anterior não tem kernel de flash attention
> dedicado e era até 2,3× mais lento em decode profundo) + `-fa on` em
> todas as entries. **Modelo que não alcança 128k é removido do zoo**
> (política 2026-10-26; precedente: K2-Horizon 40k). Ver
> [`AGENTS.md`](AGENTS.md) (regra 10).

> **Strata (removida 2026-10-14)**: os pesos (86G) foram apagados na
> limpeza do NVMe e a entry saiu do config; **imagem (`strata:latest`) e
> infra de build (`engines/strata/`) removidas em 2026-10-28** — nunca foi
> reativada; re-instalável do zero via git history se justificar.

---

## Troubleshooting

### GPU não é reconhecida

```bash
# Verificar NVIDIA Container Toolkit
docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi
```

### Modelo não carrega

```bash
# Verificar se o arquivo .gguf existe em models/
ls -la models/<dir-do-modelo>/

# Ver o log do llama-swap (swap, health checks, erros de carga)
docker logs --tail 50 llama-swap

# Ver o log do container do modelo (enquanto estiver Up)
docker logs ls-<Modelo>
```

### Falha intermitente `exit 125` na primeira carga após restart

Flake **recorrente** observado na validação e2e (task 007): a primeira carga
de um modelo após `./manage.sh start` falha às vezes com
`upstream command exited prematurely` (o `docker run` sai com `code=125`);
modelos afetados entre sessões: `bonsai-27b`, `Gemma4_12B`. Em parte
das ocorrências o retry/health-check seguinte
recupera sozinho; nas demais, o sucesso só vem em sessão posterior.
**Causa indeterminada** — a hipótese de container órfão por conflito de nome
foi enfraquecida pelo log (o start já executa `docker rm -f ls-<Modelo>`
antes do `docker run` e mesmo assim houve `exit 125`). Workaround imediato:
repetir o request, ou `./manage.sh restart`. Ao reproduzir, capturar o
stderr do `docker run` / `docker events` para diagnóstico (follow-up
registrado no plano).

### Storage cheio

```bash
du -sh models/*/
```

---

## Documentação

| Arquivo | Descrição |
|---------|-----------|
| [`AGENTS.md`](AGENTS.md) | Documentação completa do projeto |
| [`DOCKER.md`](DOCKER.md) | Guia focado em Docker |
| [`llama-swap/config.yaml`](llama-swap/config.yaml) | Entries/parâmetros dos modelos (fonte da verdade) |
| [`models/MODELS_INSTALL.md`](models/MODELS_INSTALL.md) | Instalação de modelos (Bonsai via `hf download`, etc.) |
