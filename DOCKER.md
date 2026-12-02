# Docker — Stack Oraculo (Open WebUI + agentes; serving via llama-swap no host)

Stack Docker com **Open WebUI** (interface web), **Open Terminal** (substrato
de execução agêntica), **SearXNG** (busca web), **OpenWa** (gateway WhatsApp
com MCP) e **9Router** (roteamento para providers cloud de LLM — fallback
opcional ao serving local). O **serving de LLM saiu do compose**: o antigo
serviço `llama-cpp` foi substituído pelo **llama-swap**, um **processo de
host** (fora do `docker-compose.yml`) que sobe **containers Docker efêmeros
por modelo** sob demanda.

---

## Requisitos

- **Docker** e **Docker Compose** instalados
- **NVIDIA Container Toolkit** configurado (GPU NVIDIA)
- Mínimo **10 GB** de disco livre (por modelo)

## Variáveis de ambiente (`.env`)

O `docker-compose.yml` lê os segredos do `.env` na raiz do projeto (não versionado). Criar antes de subir:

```bash
cp .env.example .env   # ou criar manualmente
```

| Variável | Descrição |
|----------|-----------|
| `WEBUI_SECRET_KEY` | Chave secreta do Open WebUI (persistência OAuth/MCP) |
| `OPEN_TERMINAL_API_KEY` | Autenticação do open-terminal (gerar com `openssl rand -hex 32`) |
| `JWT_SECRET` | 9Router — assinatura de sessões (gerar com `openssl rand -hex 32`) |
| `INITIAL_PASSWORD` | 9Router — senha do dashboard `:20128` (**nunca** deixar o default `123456`) |
| `API_KEY_SECRET` | 9Router — segredo das API keys de endpoint (gerar com `openssl rand -hex 32`) |
| `MACHINE_ID_SALT` | 9Router — salt do machine ID (gerar com `openssl rand -hex 32`) |

> O SearXNG usa `data/searxng/settings.yml` (local, gitignored) — copiar de `data/searxng/settings.example.yml` e definir um `secret_key` aleatório.

---

## Serviços (11 — sem `llama-cpp`)

> **Mudança de arquitetura (task 006 do plano llama-swap-multi-engine)**: o
> serviço `llama-cpp` e o mount do `models.ini` foram **removidos** do
> compose. O serving passou a ser o **llama-swap** (seção abaixo), que desde
> 2026-11-16 também é um **serviço do compose** (antes era processo de host).
> `docker compose config --services` → `llama-swap`, `open-webui`,
> `open-terminal`, `searxng`, `comfyui`, `mcp-playwright`, `mcp-memory`,
> `mcp-comfyui`, `9router`, `openwa`, `openwa-docker-proxy` — e `hermes`
> (profile `hermes`, fora do `up -d` default; ver seção própria abaixo).

### open-webui — Interface Web

- **Imagem**: `ghcr.io/open-webui/open-webui:main`
- **Container**: `open-webui`
- **Porta**: `8080` (rede host)
- **Estado (bind)**: `./data/open-webui → /app/backend/data` (webui.db, uploads, RAG — no repo)
- **Dependência**: `searxng` (o serving llama-swap não é serviço do compose)
- **Rede**: `host`

Interface web para interagir com os modelos. Configurada para conectar ao proxy llama-swap via `http://localhost:8081/v1`.

**Variáveis de ambiente**:

| Variável | Valor | Descrição |
|----------|-------|-----------|
| `OAI_API_BASE` | `http://localhost:8081/v1` | URL da API do llama-swap (proxy único) |
| `WEBUI_SECRET_KEY` | (gerado) | Chave secreta para persistência de tokens OAuth/MCP |
| `WEBSEARCH_ENGINE` | `searxng` | Motor de busca web nativo (usa o SearXNG) |
| `SEARXNG_QUERY_URL` | `http://localhost:8888/search?q=<query>` | Endpoint de busca do SearXNG |
| `AUDIO_REALTIME_ENABLED` | `true` | Modo LIVE (conversa de voz realtime, 2026-11-20) — botão de call do chat |
| `AUDIO_REALTIME_OPENAI_API_BASE_URL` | `http://localhost:8081/v1` | Bridge realtime → llama-swap (protocolo OpenAI Realtime; o llama-swap roteia com `?model=` no WS) |
| `AUDIO_REALTIME_MODEL` / `AUDIO_REALTIME_VOICE` | `LFM3_Omni_2B` / `female` | Modelo omni + voz TTS nativa (`female`/`male` — ver `/props` do modelo) |
| `AUDIO_REALTIME_OPENAI_API_KEY` / `AUDIO_REALTIME_TRANSCRIPTION_MODEL` | `dummy-oraculo-local` / `LFM3_Omni_2B` | Chave dummy (llama-swap não exige auth) + modelo de transcrição |

> **Modo LIVE (voz)**: o LFM3-Omni-2B **ouve o microfone nativamente** (sem STT) e responde **com texto E fala** pelo endpoint `/v1/realtime` do llama-server (protocolo OpenAI Realtime, PCM base64). Usar: abrir um chat com `LFM3_Omni_2B` selecionado e clicar no botão de **call**; o modelo carrega sozinho se estiver frio (testado). A resposta e a fala são direcionadas a **português brasileiro**: prompt explícito `pt-BR` + parâmetro TTS `language: pt` (código de idioma suportado pelo LFM3; voz continua `female`). As chaves `audio.realtime.*` vivem no `webui.db` (regra 6) — seedadas uma vez; ajustes posteriores de env NÃO vencem o banco (editar em Admin > Configurações > Áudio ou no DB diretamente).

**Compatibilidade do modo LIVE:** o Open WebUI espera a API OpenAI Realtime completa; o endpoint realtime do llama.cpp é parcial. O router oficial foi copiado para `open-webui/realtime.py` e adaptado: injeta o snapshot do chat uma vez como mensagem `user` (llama.cpp rejeita `role=system` e não suporta `conversation.item.delete`); descarta `conversation.item.truncate`; detecta início/fim de fala localmente por energia PCM (20 ms frames, limiares RMS configuráveis por `ORACULO_VAD_*` no processo) e envia `commit` + `response.create` ao fim do silêncio (700 ms por default). O transcript sintético é vazio de propósito: o cliente Open WebUI só usa o evento para destravar a resposta, enquanto o LFM3 ouve o áudio diretamente. O fork está bind-mounted em `/app/backend/open_webui/routers/audio/realtime.py`; após atualizar a imagem, compare e re-aplique as adaptações antes de recriar o serviço.

> **Importante**: `WEBUI_SECRET_KEY` é obrigatório em Docker. Sem ele, ferramentas MCP conectadas via OAuth perdem tokens entre reinicializações.

### open-terminal — Substrato de execução agêntica

- **Imagem**: `ghcr.io/open-webui/open-terminal`
- **Container**: `open-terminal`
- **Porta**: `127.0.0.1:8000` (somente localhost)
- **Estado (bind)**: `./data/open-terminal → /home/user` (workspace persistente do agente)

Transforma o Open WebUI em um *agent harness*: o modelo pode executar comandos, criar/editar arquivos, rodar código e iniciar servidores dentro do container (isolado do host).

**Conexão com o Open WebUI** (pré-configurada):

A conexão é registrada automaticamente via `TERMINAL_SERVER_CONNECTIONS` no env do open-webui e persistida no banco. Aparece como **"Oraculo Terminal"** em *Settings → Admin → Integrations → Open Terminal*.

1. No chat, selecionar o terminal pelo ícone de nuvem (☁) no input
2. Se precisar recriar manualmente: URL `http://localhost:8000`, API Key = valor de `OPEN_TERMINAL_API_KEY`, Auth Type `Bearer`

> ⚠️ Essas variáveis são `ConfigVar`: o valor persistido no banco (`data/open-webui/webui.db`) tem precedência sobre o env após a primeira inicialização. Para mudar a conexão, use a UI admin ou edite `terminal_server.connections` no `webui.db`.

> O modelo precisa ter **Function Calling = Native** (padrão desde v0.10.0) em *Workspace → Models*.

### searxng — Metabuscador

- **Imagem**: `searxng/searxng`
- **Container**: `searxng`
- **Porta**: `127.0.0.1:8888` (somente localhost)
- **Config (bind)**: `./data/searxng/settings.yml → /etc/searxng/settings.yml`

Metabuscador privado (agrega Google, Bing, DuckDuckGo etc. sem rastreamento). O Open WebUI o usa como motor de busca web nativo via `WEBSEARCH_ENGINE=searxng`. O `settings.yml` habilita `formats: [html, json]` — **o JSON é obrigatório** para a integração.

Teste manual:

```bash
curl "http://localhost:8888/search?q=teste&format=json"
```

### openwa — Gateway WhatsApp (MCP)

- **Imagem**: `ghcr.io/rmyndharis/openwa:main`
- **Container**: `openwa`
- **Porta**: `127.0.0.1:2785`
- **MCP Streamable HTTP**: `POST http://localhost:2785/mcp`
- **Auth**: header `X-API-Key` ou `Authorization: Bearer <key>` — a key é gerada na primeira inicialização e salva em `data/openwa/.api-key`
- **Estado (bind)**: `./data/openwa → /app/data`, `./data/openwa/sessions → /app/data/sessions`

Gateway WhatsApp com MCP habilitado. Sessões persistidas (sqlite + `data/openwa/sessions`) iniciam automaticamente no boot do container (`AUTO_START_SESSIONS=true`).

**Webhooks e SSRF (2026-11-24)**: o openwa tem guarda SSRF própria que bloqueia
webhooks para endereços privados/loopback — inclusive `172.17.0.1` (o host visto
de dentro do container). Liberado via `SSRF_ALLOWED_HOSTS=172.17.0.1` no env do
serviço. Em uso: ponte **wa-ia-bridge** (`~/wa-ia-bridge/`, systemd user
`wa-ia-bridge.service`, porta 8790) — macro `!ia <pergunta>` no chat "Eu Mesmo"
(`127350243086471@lid`) dispara webhook (`message.received`+`message.sent`,
filtrado por `chatId`+`fromMe`), consulta o Open WebUI (modelo GLM-5.3-Flash) e
responde no mesmo chat como `🤖 *resposta em negrito*` — a conversa vive num
chat real do Open WebUI ("WhatsApp 🤖", id persistido no config da ponte).
Segundo webhook (`d56a7ec1`, todos os chats, só `fromMe`) atende o `!resume`
(histórico do dia → transcrição → `📋 *resumo*` no próprio chat) e o `!ia`
nos DEMAIS chats: contexto = todas as mensagens de hoje daquele chat
(efêmero, nada gravado no Open WebUI) — no chat "Eu Mesmo" o `!ia` segue na
conversa persistente. ATENÇÃO: em chats com outras pessoas, o comando `!ia`/
`!resume` digitado e a resposta da IA ficam visíveis para todos do chat.
Dedup por id de mensagem na ponte (o chat "Eu Mesmo" cai nos dois webhooks).
**Formatação**: as respostas da IA passam por conversor markdown→WhatsApp
(`md_to_wa` na ponte: `**x**`→`*x*`, `# título`→`*título*`, tabelas→lista,
`[t](url)`→`t: url`, bullets `* `→`- `) e os system prompts já exigem o
formato WhatsApp (`*negrito*`, `_itálico_`, listas com `-`, sem markdown).

### 9router — Proxy de roteamento para providers cloud de LLM

- **Imagem**: `decolua/9router:0.5.95` (pinada)
- **Container**: `9router`
- **Porta**: `127.0.0.1:20128` (somente localhost)
- **Dashboard**: `http://localhost:20128/dashboard` (login = `INITIAL_PASSWORD`)
- **API OpenAI-compatible**: `http://localhost:20128/v1` (API key gerada no dashboard)
- **Estado (bind)**: `./data/9router → /app/data` (SQLite: contas, providers, quotas)

Proxy local (MIT) que agrega 40+ providers de LLM atrás de um endpoint
único, com fallback automático (Subscription → Cheap → Free). No oraculo é
**camada cloud opcional** — o serving local (llama-swap) é o caminho
primário; o 9router entra quando o modelo local não basta ou a GPU está
ocupada (jogo/ComfyUI).

**Providers** (conectar em *Dashboard → Providers*):

| Tier | Provider | Custo |
|------|----------|-------|
| Free | **Gemini** (key do pi) | free tier — **ativo, validado e2e** (`gemini/gemini-3.x-*`) |
| Free | OpenCode Free | **bloqueado na origem** (out/2026): opencode.ai responde `403 FreeTierError` fora do cliente OpenCode |
| Free | Kiro AI | ~50 créditos/mês (OAuth interativo no dashboard) |
| API-key | OpenRouter, Groq, NVIDIA NIM, GLM, MiniMax… | paga-se direto ao provider (NIM conectada, mas a key do pi **não tem acesso a chat** — só lista modelos) |

**Uso no Open WebUI**: conexão **já registrada** no `webui.db` (índice 4 de
`openai.api_base_urls`/`api_keys`, `prefix_id: 9r` — os modelos aparecem como
`9r.gemini/...` ao lado dos locais do llama-swap). Foi gravada direto no banco
(que tem precedência sobre env, regra 6) — para mudar, editar a conexão na UI
ou em `openai.api_*` no `webui.db`. Também configurado no **opencode**
(provider `router9` em `~/.config/opencode/opencode.json`) e no **pi**
(provider `9router` em `~/.pi/agent/models.json`).

**Segurança**: `INITIAL_PASSWORD` obrigatória no `.env` (o default do app é
`123456`); bind `127.0.0.1` — nunca expor a porta para fora da máquina.
Prompts que passam pelo proxy saem para os providers cloud.

> **Posicionamento**: conveniência, NÃO infraestrutura. Tiers free mudam ou
> descontinuam sem aviso (iFlow/Qwen Code/Gemini CLI já saíram do ar em
> 2026) — não construir workflow dependendo deles. Não rotear assinaturas
> pagas por ele (zona cinzenta de ToS).

### openwa-docker-proxy — Proxy do Docker socket

- **Imagem**: `tecnativa/docker-socket-proxy:v0.4.2`
- **Container**: `openwa-docker-proxy`
- **Acesso**: somente leitura ao Docker socket, com operações mínimas liberadas (`CONTAINERS`, `IMAGES`, `VOLUMES`, `INFO`, `PING`, `POST`, `DELETE`)

Único container com acesso ao Docker socket **de escopo restrito** (allowlist de endpoints); o openwa o usa via `DOCKER_HOST=tcp://openwa-docker-proxy:2375`. O outro container que fala com o socket é o **llama-swap**, mas em escopo total (`/var/run/docker.sock` r/w) e por necessidade: é ele quem executa `docker run`/`docker rm` dos containers de modelo.

### mcp-playwright — Playwright MCP (ferramenta de navegador)

- **Imagem**: `mcr.microsoft.com/playwright/mcp:v0.0.83` (pinado)
- **Container**: `mcp-playwright` (`network_mode: host`)
- **MCP Streamable HTTP**: `http://localhost:8931/mcp` (bind `127.0.0.1`)
- **`shm_size`**: 1 GiB (chromium estoura o `/dev/shm` padrão de 64 MiB)

O entrypoint da imagem já traz `--headless --browser chromium --no-sandbox`;
o `command` do compose só acrescenta `--port 8931 --host 127.0.0.1`. Usa rede
host de propósito: em bridge o `localhost` do container é o próprio container e
o navegador não alcança `:8080`/`:8081`/`:8888` (`ERR_CONNECTION_REFUSED`); com
rede host o bind tem de ser `127.0.0.1` para não expor o MCP na LAN. Serve para
o agente abrir URL, clicar, preencher formulário, ler SPA e tirar screenshot
(25 tools: `browser_navigate`, `browser_click`, `browser_snapshot`, …).

### mcp-memory — Grafo de conhecimento (stdio → HTTP)

- **Imagem**: `supercorp/supergateway:4.1.0` (pinado)
- **Container**: `mcp-memory` (`user: 1000:1000`)
- **Porta**: `127.0.0.1:8932`
- **MCP Streamable HTTP**: `http://localhost:8932/mcp`
- **Volumes**: `./mcp-data → /data` (o `memory.json`), `./mcp-data/npm-cache → /tmp/npm-cache`

`@modelcontextprotocol/server-memory` é **stdio-only**; o supergateway faz a
ponte stdio → Streamable HTTP (`--outputTransport streamableHttp --stateful
--sessionTimeout 300000`). O mesmo `mcp-data/memory.json` é usado pelo **memory
do opencode** (`MEMORY_FILE_PATH` em `~/.config/opencode/opencode.json`), ou
seja, um único grafo compartilhado entre os dois clientes.

> **Gotchas**: (1) montar o `memory.json` como **arquivo** quebra a gravação —
> o server faz rename atômico e recebe `EBUSY` sobre bind mount de arquivo
> único; monte o **diretório**. (2) rodando como root o arquivo ficava
> `root:root` e o opencode (uid 1000) não conseguia escrever — daí o
> `user: "1000:1000"` com cache do npm em diretório do próprio usuário.

### mcp-comfyui — MCP OFICIAL da Comfy-Org (comfy-mcp) p/ os modelos

- **Imagem**: `mcp-comfyui:latest` (build local — `./mcp/comfy-mcp/`)
- **Container**: `mcp-comfyui` (`network_mode: host`, `user: "1000:1000"`)
- **Porta**: `127.0.0.1:8933`
- **MCP Streamable HTTP**: `http://localhost:8933/mcp`
- **Upstream**: `comfy-mcp==0.11.0` (Comfy-Org, PyPI) + `comfy-cli==1.29.0`
  (piso ≥ 1.14.0 exigido em runtime) + supergateway 4.1.0 (ponte
  **stdio → Streamable HTTP**, mesmo padrão do `mcp-memory`)
- **Rollback**: servidor anterior (joenorton + patch oraculo, tools curadas
  `generate_image`/`edit_image`) preservado em `./mcp/comfyui-mcp-server/` —
  troque o `build:` do serviço de volta p/ esse dir e `docker compose build mcp-comfyui`

Substituiu (2026-12-01) o mcp-comfyui do joenorton. Diferença-chave: em vez
de 2 tools curadas com schema PARAM_*, expõe as **41 tools do comfy-mcp** —
o agente orquestra com `list_workflow_slots` → `set_workflow_slot` →
`run_workflow` → `fetch_outputs` (o Note dentro do template descreve o fluxo).

- **Templates**: `comfyui/mcp-workflows/*.json` são API-format (só
  referência/rollback — os placeholders `PARAM_*` NÃO podem rodar). A versão
  que o agente usa é **`*.ui.json` (frontend-format)**, gerada pelo conversor
  `python3 comfyui/mcp-workflows/convert_api_to_ui.py` (consulta o
  object_info live; widgets_values em forma de dict nomeado). O entrypoint
  copia tudo de `/workflows/` (`:ro`) p/ `/workspace/workflows/` (rw) a cada
  start — `set_workflow_slot` edita a CÓPIA, o repo fica intocado.
- **Por que defaults tipados**: o guard anti-corrupção do comfy-mcp
  recusa escrever em slot cujo valor atual contradiz o tipo declarado —
  string `PARAM_INT_WIDTH` num slot INT era recusado (`refusing to set ...`).
  Por isso os `.ui.json` carregam defaults reais (1024x1024, steps 8,
  seed 0, `""`), nunca placeholders.
- **Fluxo do agente**: `list_workflow_slots(/workspace/workflows/<x>.ui.json)`
  → `set_workflow_slot` (ex.: `6.prompt`, `5.width`, `7.seed`) →
  `run_workflow(wait=true, timeout_seconds>=300 — wake frio do gpu-shim)` →
  `fetch_outputs(prompt_id, out_dir='/workspace/outputs')`.
  Outputs caem em `/tmp/oraculo-comfyui/output/oraculo/` (bind do ComfyUI real).
- **Alvo**: `COMFY_LOCAL_URL=http://127.0.0.1:8188` (gpu-shim, NUNCA `:8189`
  — a liberação de VRAM do LLM é do shim, regra 8). `system_stats`/`free_memory`
  não levam `--host`: o `COMFY_LOCAL_URL` é o que reponta o comfy-cli inteiro.
- **Workspace do comfy-cli**: mínimo/sentinelas (`/workspace/ComfyUI/`) —
  `comfy set-default` exige ≥4 markers (`main.py comfy nodes.py comfy_extras
  comfy_api`); arquivos VAZIOS de propósito: `launch/update/stop` do comfy-mcp
  falham em vez de subir um ComfyUI fantasma dentro do container MCP (o ciclo
  de vida é do container `comfyui`).
- **Telemetria off**: `COMFY_NO_TELEMETRY=1` + `DO_NOT_TRACK=1`.
- **Conexão no Open WebUI**: inalterada — mesma chave
  `tool_server.connections` (`http://localhost:8933/mcp`, sem auth); a porta
  foi mantida de propósito p/ o `webui.db` não precisar de toque (regra 6).

> **Gotchas 2026-12-01**: (1) `comfy workflow` (slots) só aceita
> frontend-format — API-format dá `workflow_not_frontend_format`; (2) bind
> mounts que não existem no host são criados pelo docker como **root** —
> `data/comfy-mcp/workflows/` quebrou o `cp` do entrypoint (uid 1000); crie
> o diretório com o usuário certo antes do `up`; (3) o `server_info` reporta
> `server.running: false` mesmo com o ComfyUI de pé — ele só enxerga servidor
> lançado PELO comfy-cli; o teste de verdade é `system_stats`.

> **Previews em JPEG (regra herdada do patch hunk 5 do servidor antigo,
> 2026-11-09 — continua valendo p/ qualquer tool MCP que devolva imagem)**:
> `view_image` e inline previews devem devolver **JPEG/PNG**, nunca WebP.
> O llama.cpp (mtmd/stb_image) não decodifica WebP — a imagem voltava no
> request seguinte como tool result e derrubava o stream com 400
> `Failed to load image or audio file` (`failed to decode webp buffer`), ou
> segfault (exit 139) no fork bonsai-ada → pi mostrava
> `Stream ended without finish_reason`. O comfy-mcp oficial salva PNG
> (SaveImage) — compatível.

> **Rollback da integração nativa**: ela não foi removida, só desligada —
> `image_generation.enable=false` e `images.edit.enable=false` no
> `webui.db` (workflow/nodes/base_url preservados no banco). Reverter é
> religar as duas chaves (e desabilitar a conexão `comfyui` se quiser
> evitar tools duplicadas).

### hermes — Hermes Agent (porteiro `hermes-gate`)

Agente autônomo pessoal (Nous Research, MIT) — **exceção controlada** ao
design não-autônomo: só roda quando o PC não está em uso, pois divide a
mesma 3060 Ti (8 GB) com o desktop/jogos.

**Serviço `hermes` no compose (profile `hermes`, fora do `manage.sh start`)**:
imagem `nousresearch/hermes-agent` pinada em `v0.22.2`, `command: gateway
run` (Telegram/Discord/Slack/WhatsApp/Signal), estado persistente em
`data/hermes/` (`HERMES_HOME=/opt/data`; memória, skills, sessões e
`config.yaml` sobrevivem a stop/start). `restart: no` de propósito — quem
acorda/pará o container é o porteiro, nada revive sem passar por ele.
`network_mode: host` pelo mesmo motivo dos demais containers que falam com
o llama-swap: o proxy escuta só em `127.0.0.1` (gateway API do Hermes em
`8642`, loopback).

**Porteiro `bin/hermes-gate.sh` (systemd --user, unit em
`bin/hermes-gate.service`)** — decide o estado do container a cada 20 s:

- **ACORDA**: tela bloqueada (`hyprlock` rodando) por 3 checagens
  consecutivas (~60 s) **e** nenhum jogo na GPU;
- **DORME**: tela destravada (stop imediato, SIGTERM + 10 s de graça — o
  estado persiste em `data/hermes/`) **ou** processo GPU fora da allowlist
  do oráculo usando ≥ 1,5 GiB (jogo rodando com a sessão travada);
- ao fechar **por jogo**, pede `GET :8081/unload` ao llama-swap para
  devolver a VRAM (mesmo endpoint do gpu-shim); o próximo request recarrega;
- log em `logs/hermes-gate.log`.

Instalação do porteiro (uma vez):

```bash
mkdir -p ~/.config/systemd/user
cp bin/hermes-gate.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now hermes-gate
```

Setup único do Hermes (wizard interativo; escolher "Custom endpoint" com
`http://localhost:8081/v1`, sem API key, e o nome da entry —
ex.: `LFM2.5_24B_A2B`; o Hermes exige ≥ 64k de contexto, floor do
oraculo é 128k). Alternativa sem TTY (usada nesta instalação):

```bash
mkdir -p data/hermes
docker compose --profile hermes run --rm hermes setup   # wizard completo (TTY)
# ou, ponta a ponta sem wizard:
docker compose --profile hermes run --rm hermes config set model.provider custom
docker compose --profile hermes run --rm hermes config set model.base_url http://localhost:8081/v1
docker compose --profile hermes run --rm hermes config set model.default LFM2.5_24B_A2B
```

Depois do setup, configurar os canais de mensagem (`hermes gateway setup`
dentro do wizard ou `docker exec -it hermes hermes gateway setup`). O
container também serve de TUI interativa:

```bash
docker compose --profile hermes run --rm hermes        # TUI (usa o mesmo estado)
docker logs -f hermes                                  # log do gateway
```

Modelo padrão sugerido: `LFM2.5_24B_A2B` (~47-53 tok/s decode, agêntico,
~6 GiB — cabe no orçamento da placa de 8 GB). Era a `LFM2.5_24B_A2B_IQ2_M`
(~106 tok/s), removida em 2026-12-01 por não caber mais. Trocar a entry é
uma linha em
`data/hermes/config.yaml` (`model.default`). Quando o Hermes chama o
llama-swap com o modelo dormindo, o wake + resposta leva ~31 s (regra 9 do
AGENTS.md); em modelos com page cache quente, ~2-4 s.

`./manage.sh stop` também para o hermes explicitamente (o `compose down`
não alcança serviços de profile).

### Conexões MCP do Open WebUI (`tool_server.connections`)

O Open WebUI fala MCP **somente via Streamable HTTP** (sem stdio nativo). As
conexões ficam na chave `tool_server.connections` do `webui.db` — **o banco tem
precedência sobre o env `TOOL_SERVER_CONNECTIONS`** depois da primeira
inicialização (mesma regra do `WEBSEARCH_ENGINE`). Registradas (admin-only,
`config.access_grants` vazio):

| id | URL | Origem |
|----|-----|--------|
| `openwa` | `http://localhost:2785/mcp` | compose (bearer) |
| `context7` | `https://mcp.context7.com/mcp` | SaaS (sem auth) |
| `playwright` | `http://localhost:8931/mcp` | compose |
| `memory` | `http://localhost:8932/mcp` | compose |
| `comfyui` | `http://localhost:8933/mcp` | compose (geração/edição de imagem — 2026-11-09) |

No chat, as tools entram pelo seletor de ferramentas (o request leva
`tool_ids: ["server:mcp:<id>"]`). Verificar de fora da UI, com o próprio
cliente do Open WebUI:

```bash
docker exec -i open-webui python - <<'PY'
import asyncio
from open_webui.utils.mcp.client import MCPClient
async def main():
    c = MCPClient(); await c.connect("http://localhost:8932/mcp")
    print([t["name"] for t in await c.list_tool_specs()])
asyncio.run(main())
PY
```

> O log de startup `Initialized 0 tool server(s)` **não** é erro: o
> pre-fetch só cobre conexões `openapi`; MCP é conectado sob demanda por
> `connect_mcp_server()` a cada request.

### comfyui — Geração/edição de imagens (Qwen-Image 2.1 Turbo)

- **Imagem**: `yanwk/comfyui-boot:cu130-slim-v2-20261027` (pinada; ComfyUI
  v0.43.0 + ComfyUI-Manager, **torch 2.13.0+cu130 / Python 3.13** — migrado do
  `cu126-slim-20261019` em 2026-10-31; suporte nativo FLUX.3 Klein —
  `Flux3LayoutPrompt`, `ReferenceMultiLatent`, `CreateBoundingBoxes`,
  `CLIPLoader` tipo `flux3` — todos built-in do core ≥ v0.41.0).
  **MOTIVAÇÃO**: o core ≥ v0.42 usa comfy-kitchen/aimdo e EXIGE torch cu130+
  para os kernels CUDA otimizados; com torch cu126 do cozy anterior o backend
  `cuda` subia `disabled: True` e os paths `int8_convrot`/`w4a8` caíam no
  fallback eager — o Prompt Enhancer (checkpoint `qwen3vl w4a8`) despencava de
  ~40 t/s para ~1 t/s (cara de CPU). Validado na troca: backend `cuda`
  `disabled: False`, geração e2e OK.
- **Container roda como `1000:1000` (jocic)** — os binds ficam editáveis no
  host sem root; `/dev/nvidia*` é 666 então a GPU funciona sem grupo extra.
  Pegadinhas da migração: (a) o entrypoint da imagem faz `cp --archive` do
  bundle, e como usuário 1000 o chown→root falha — por isso a 1ª subida
  pre-copia o bundle via container efêmero root + `chown -R 1000:1000`;
  (b) `HOME` do uid 1000 é `/` (root-owned) — o pre-start fixa `HOME=/root`;
  (c) `python3` no PATH é um **3.12 base** sem torch — a imagem roda o core e
  o pre-start em **`python3.13`**; (d) a slim cu130 NÃO traz `aiohttp`
  (necessário ao gpu-shim) — o `pre-start.sh` auto-instala em `/root/.local`
  (persiste no volume; no pin 20261027 o aiohttp já vem no python3.13 da
  imagem — o auto-heal ficou como rede de segurança);
  (e) o 3.12 do pin 20261027 PERDEU o Pillow que a cu126 antiga trazia —
  a criação do `placeholder.png` no pre-start usava `python3` e o import de
  PIL falhava; o status do `if` propagava pelo `source` e o `set -e` do
  entrypoint derrubava o container em crash loop (corrigido 2026-10-31:
  pre-start usa `python3.13` e termina com `true`; sempre avaliar qualquer
  comando novo do pre-start no python certo — o erro só aparece no
  `docker logs comfyui`, não no log do compose).
  Cuidado extra: o `/tmp/oraculo-comfyui` é volátil e, se recriado por um
  processo root, o bind fica inacessível ao uid 1000 (`PermissionError` no
  placeholder e no `input/3d`) — corrigir com container efêmero root:
  `docker run --rm --user 0 -v /tmp/oraculo-comfyui:/fix <imagem> chown -R 1000:1000 /fix`.
- **`/root` em volume nomeado `comfyui-root`** (migrado do anônimo em
  2026-10-31; sobrevive a `docker compose down` e recriação). O entrypoint SÓ
  copia o bundle da imagem para `/root/ComfyUI` se `main.py` não existir —
  atualizar a tag da imagem NÃO atualiza o core enquanto o código velho
  sobreviver no volume. Para atualizar: parar o container, apagar dentro do
  volume TUDO em `/root/ComfyUI` EXCETO os bind mounts (`custom_nodes`,
  `input`, `output`, `user`, `models` — apagar dentro deles destrói dados do
  host) e, por causa do `cp --archive` como usuário 1000, re-copiar o bundle
  via container efêmero root + `chown -R 1000:1000 /root` antes de subir.
  (feito em 2026-10-23 para v0.38.2→v0.42.1 e 2026-10-31 para cu126→cu130)
- **Container**: `comfyui` (`network_mode: host`) — UI/API em
  `http://localhost:8188` via gpu-shim; ComfyUI em `127.0.0.1:8189`
- **`gpus: all`** (o daemon já tem runtime nvidia default; ver `comando.txt`)
- **`CLI_ARGS=--disable-smart-memory`**: descarrega os pesos da VRAM para RAM
  ao fim de cada geração. Sem isso o ComfyUI retém ~4-6 GB e a próxima carga
  de LLM no llama-swap dá OOM. Custo: recarregar pesos da RAM na run seguinte
  (segundos, irrelevante no turbo de 8 passos).

**Modelos** (fonte da verdade: `models/comfyui/`, montado em
`/root/ComfyUI/models`; guia de instalação: `models/MODELS_INSTALL.md`).
**2026-11-24**: `models/comfyui/` é um **symlink → `/run/media/jocic/XRAYLAB/comfyui`**
(119 GB movidos do NVMe p/ o SSD XRAYLAB `/dev/sdb` p/ liberar espaço — o docker
resolve o symlink no start do container; instalar modelo novo = gravar em
`/run/media/jocic/XRAYLAB/comfyui/`). **Fixado no `/etc/fstab` em 2026-12-01**
(UUID `2281ecf6-7148-4ca0-ac7e-2836474cf592`, `defaults,nofail,x-gvfs-show` —
monta no boot sem travar se o SSD estiver fora; até então era automount do
udisks e um reboot deixava o ComfyUI sem modelos, com o `docker start
comfyui` falhando em `error while creating mount source path`).

| Papel | Arquivo | Tamanho |
|-------|---------|---------|
| Difusão | `diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors` | 7,26 GB |
| Text encoder | `text_encoders/qwen3vl_8b_w4a8.safetensors` | 5,9 GB |
| VAE | `vae/qwen_image_2.1_vae_bf16.safetensors` | 645 MB |

O `int8_convrot` é nativo do ComfyUI (sem custom node) e mais rápido que
GGUF em Ampere — decisão validada: os GGUFs de difusão foram removidos
(`ComfyUI-GGUF` nem é instalado). **Exceção 2026-11-02**: o fork
`ComfyUI-GGUF-Loader` (ChrisColeTech, CCTech Suite — city96 com PRs
backportados, incl. Qwen3-VL text encoder) instalado em
`./comfyui/custom_nodes/` p/ carregar DiT/CLIP em GGUF quando útil.
Dep `gguf` instalada com `docker exec -u root comfyui pip install gguf`
(cai no site-packages do python3.13 — recriar o container exige repetir;
o `python3` do PATH é o 3.12 do sistema, sem relação). 101 nodes
registrados; os opcionais (TTS etc.) ficam desabilitados sem suas deps —
esperado.

**Volumes**: `./models/comfyui → /root/ComfyUI/models`;
`./comfyui/{custom_nodes,user}` → idem no container; caches de
HF/torch em binds no repo (`./data/comfyui/hf-cache`, `./data/comfyui/torch-cache`).
**`input` e `output` vivem FORA do repo, em `/tmp/oraculo-comfyui/{input,output}`
(voláteis — esvaziam no reboot; o `input` é só a área de upload transitório da
edição e o `output` é lixo de teste, nada a preservar). O `placeholder.png`
obrigatório do input é recriado a cada boot pelo `pre-start.sh`.

- `./comfyui/user-scripts` → `/root/user-scripts`: `pre-start.sh` (sourced
  pelo entrypoint) sobe o gpu-shim; log em `comfyui/user/gpu-shim.log`.
- O entrypoint copia o bundle `/default-comfyui-bundle/ComfyUI` para
  `/root/ComfyUI` no primeiro boot com `--no-clobber` — os binds vazios são
  populados automaticamente (inclusive o Manager em `custom_nodes`).
- O núcleo do ComfyUI vive na camada gravável do container: persiste entre
  restarts, mas **recriar o container** volta ao snapshot da imagem (pip
  installs do usuário vão para `/root/.local`, mesmo comportamento).
- Saídas em `/tmp/oraculo-comfyui/output/` (volátil — some no reboot); workflows API versionados
  em `./comfyui/workflows/`.

**Templates da UI nativa** (override de template): os oficiais
`image_qwen_image_2_1_{t2i,image_edit}` foram adaptados à nossa stack
(turbo int8 + w4a8, 8 passos) e vivem versionados em
`comfyui/workflows/templates/`, instalados em
`comfyui/user/default/workflows/` (o frontend do ComfyUI checa esse
override antes do template embutido, que aponta para os modelos
não-turbo/int8 que não temos).

**Gotcha do shim**: o frontend pede userdata com `%2F` codificado
(`/api/userdata/workflows%2Ffoo.json`) e o backend decodifica — mas
`rel_url.path` do aiohttp já decodifica, o que quebrava a rota
(`/userdata/{file}` é de segmento único). O shim repassa
`request.raw_path` (percent-preserved) por isso. Sintoma do bug anterior:
override de template dava 404 e a UI nativa carregava o builtin com
modelos ausentes.

**Workflows API para o Open WebUI** (adaptados dos templates oficiais
`image_qwen_image_2_1_{t2i,image_edit}`; turbo = 8 passos, CFG 1, euler/simple):

| Workflow | Arquivo |
|----------|---------|
| Text-to-image | `comfyui/workflows/qwen_image_2_1_turbo_t2i_api.json` |
| Edição de imagem | `comfyui/workflows/qwen_image_2_1_turbo_edit_api.json` |

Grafo essencial (ambos): `UNETLoader` → `QwenImage21Cache` → `KSampler`;
`CLIPLoader (qwen_image)` + `VAELoader` → `TextEncodeQwenImage21`. No t2i o
latente vem de `EmptyLatentImage`; na edição vem da **saída 2 do encoder**
(a referência define o canvas). Slots de referência no API JSON usam a chave
`images.image_1` (não `image_1` — validação aceita ambas, a execução não).

**Configuração no Open WebUI** (gravada em `webui.db` — banco tem precedência
sobre env, regra 6; reconfigurável em Admin > Settings > Images):

> **DESATIVADA em 2026-11-09** em favor do MCP (`mcp-comfyui`, seção acima):
> `image_generation.enable=false` + `images.edit.enable=false` — os params
> de workflow vazando na interface das tools confundiam os modelos. A
> receita abaixo (workflow + nodes + base_url) está PRESERVADA no banco
> para rollback; religar as duas chaves `enable` (e desabilitar a conexão
> MCP `comfyui` p/ não duplicar tools) restaura o comportamento antigo.

| Chave | Valor |
|-------|-------|
| `image_generation.enable` / `engine` | `true` / `comfyui` |
| `image_generation.model` | `qwen_image_2.1_turbo_int8_convrot.safetensors` |
| `image_generation.size` / `steps` | `1024x1024` / `8` |
| `image_generation.comfyui.base_url` | `http://localhost:8188` |
| `image_generation.comfyui.workflow` + `.nodes` | t2i API JSON + mapeamento |
| `images.edit.enable` / `engine` | `true` / `comfyui` |
| `images.edit.comfyui.base_url` / `workflow` / `nodes` | mesmo server + edit API JSON |

Mapeamento de nós (`nodes`: `[{"type","node_ids","key"}]`; types: `model`,
`prompt`, `negative_prompt`, `image`, `width`, `height`, `n`, `steps`, `seed`):

| Parâmetro | t2i | edit |
|-----------|-----|------|
| prompt | `prompt` → nó 6 | `prompt` → nó 6 |
| model | `unet_name` → nó 1 | `unet_name` → nó 1 |
| width/height | → nó 5 (EmptyLatentImage) | — (canvas vem da referência) |
| steps/seed | → nó 7 (KSampler) | — |
| image | — | `image` → nós **5 e 10** (LoadImage; upload automático) |

> **Seed**: o mapeamento tem a entrada
> `{"type":"seed","node_ids":["7"],"key":"seed"}` — o Open WebUI sorteia a
> seed a cada chamada (`payload.seed if payload.seed else random.randint()`
> em `utils/images/comfyui.py`; o `CreateImageForm` não expõe o campo).
> Entre 2026-10-15 e 2026-10-20 a seed foi fixada em 42 (entrada removida do
> mapeamento + valor gravado no nó 7 do `webui.db`) — revertido a pedido.
>
> **Gotcha da codificação dupla** (ao editar o `webui.db` com Python): o
> valor de `*.comfyui.workflow` é um JSON **dentro** de JSON (o Open WebUI
> faz `json.loads` na leitura e o campo `ComfyUIWorkflow.workflow` é `str`).
> Gravar `json.dumps(json.dumps(w))` — se gravar o dict com uma codificação
> só, toda tool call de imagem falha com `ValidationError: 1 validation
> error for ComfyUIWorkflow` → `400: Something went wrong :/` no log do app.
> Parar o `open-webui` antes de editar (a config é cacheada em memória e
> reescrita em runtime; backup prévio recomendado). O banco tem precedência
> sobre os arquivos em `comfyui/workflows/` (regra 6).

**Múltiplas imagens na edição (10 slots)**: a tool `edit_image` do Open
WebUI aceita lista (`image_urls`), o router faz upload de todas e o
mapeamento distribui `image[i] → node_ids[i]` — `node_ids ["5","10".."18"]`
ligam os 10 slots do `TextEncodeQwenImage21` (`images.image_1`..`image_10`):
a 1ª imagem é a editada, as demais são referências endereçáveis no prompt
como `<image2>`..`<image10>` (o nó aceita 16; 10 é o que o template oficial
liga). Sem imagem num slot, o LoadImage correspondente carrega
`input/placeholder.png` (64×64, cinza).

> **`input/placeholder.png` é OBRIGATÓRIO** (64×64 cinza): os 9 slots vazios
> do workflow de edição apontam para ele e a validação do ComfyUI rejeita o
> prompt com `Invalid image file: placeholder.png` (HTTP 400) se faltar.
> Recriado automaticamente a cada boot pelo `pre-start.sh`; manual:
> `docker exec comfyui python3 -c "from PIL import Image;
> Image.new('RGB',(64,64),(128,128,128)).save('/root/ComfyUI/input/placeholder.png')"`.
> **Nunca apagar o diretório de um bind mount com o container rodando**
> (vale para `/tmp/oraculo-comfyui/*` e para os binds do repo): o mount fica
> órfão no container e as escritas falham com ENOENT (sintoma: outputs
> "somem") — `docker restart comfyui` remonta.

**Scripts de API** (chamada direta pelo agente/skill, stdlib pura; passam
SEMPRE pela porta 8188 do gpu-shim — regra 8): `comfyui/user-scripts/
generate_image.py` (t2i) e `edit_image.py` (edição; 1ª `--image` define o
canvas, `--ref` extras viram `<image2>`..`<image10>`). Ambos imprimem o
caminho do PNG em `/tmp/oraculo-comfyui/output/` na stdout e aceitam `--seed`.
**Artefatos em edições são problema de seed, validado 2026-10-25** (caneca
t2i seed 1234 → "make the mug white"): editar com a MESMA seed da geração
da imagem base reproduz o padrão de ruído inicial correlacionado e a saída
sai com granulado oversaturado/deformado; seeds distintas saem limpas
(7 e 999 limpos no mesmo teste). Regra prática: na edição NUNCA reutilizar
a seed da geração original — sem `--seed` os scripts sorteiam aleatório,
que é o caminho saudável; se uma edição pontual sair com artefatos, trocar
a seed resolve.

**`resolution=0` no nó 6 é obrigatório com referências**: o parâmetro define
o orçamento de pixels para REDIMENSIONAR cada referência — com o default
1024, cada placeholder de 64×64 era ampliado para ~1024² e entrava com
~4k tokens na sequência do DiT (9 placeholders ≈ +36k tokens → OOM no
KSampler com CUDA a ~100 MiB livres). Com 0, cada referência entra no
tamanho próprio (o canvas vem do latente do encoder, ou seja, do tamanho
de image_1). Validado: 1 imagem + 9 placeholders sem degradação (42,5%
alterados, igual ao baseline) e composição com 3 imagens (99,6%).

**Referências grandes custam caro**: 10 fotos de 12 MP viram dezenas de
milhões de tokens de atenção — se uma edição de muitas referências der OOM
ou ficar lenta, é o tamanho delas, não o engine.

**VRAM COMPARTILHADA** (a mesma 3060 Ti 8 GB do llama-swap e do desktop) — a
liberação é bidirecional e automática, sem job em background:

- **DiT → LLM**: `CLI_ARGS=--disable-smart-memory` descarrega os pesos para
  RAM ao fim de cada geração; a VRAM cai para **~104-220 MiB** (só contexto
  CUDA — medido 2026-11-09; `POST /free` não derruba esse piso, só
  `docker stop comfyui`). O próximo request de chat recarrega o LLM
  normalmente.
- **LLM → DiT**: o ComfyUI escuta em `127.0.0.1:8189` atrás do **gpu-shim**
  (`comfyui/user-scripts/gpu-shim.py`, sobe via `pre-start.sh` na porta
  canônica 8188). O shim repassa HTTP e WebSocket e, no caminho de geração
  (Open WebUI/API sem `Origin` da UI; **desde 2026-10-20 também o POST
  /prompt da própria UI nativa no navegador** — antes o gate por `Origin`
  excluía a UI inteira e gerar pelo navegador com o LLM carregado falhava),
  avalia a VRAM livre via `nvidia-smi`: se < `FREE_THRESHOLD_MIB`, chama
  `GET :8081/unload` do llama-swap (síncrono, ~0,5 s) e espera a VRAM
  estabilizar/aparecer antes de repassar. **O limiar era 8192 (o pico do
  DiT+VAE na 3060 12 GB) e foi corrigido para 6400 em 2026-12-01**: num
  total de 8192 MiB ele era inalcançável, então o shim descarregava o LLM
  em TODA geração e ainda esperava os 45 s. Agora, com o LLM dormindo/fora
  (~6,7 GiB livres) o caminho normal passa direto. O teardown do processo do LLM
  pode levar dezenas de segundos — o shim aguenta isso (teto 45 s, encerra
  cedo se estável). O polling da UI nativa (GET) **nunca** descarrega.
  O shim também reescreve a porta do `Origin` (8188→8189) ao repassar —
  o middleware `origin_only` do ComfyUI rejeita com 403 quando
  `Host != Origin` em loopback (Host chega como :8189).
  NUNCA chamar o :8189 diretamente de clientes externos — bypassa o shim
  (a liberação de VRAM não roda) e o Origin mismatch dá 403 no POST.
- Sem modelo LLM carregado, o shim não faz nada (VRAM livre > 6,4 GiB). A
  geração de imagem **cabe** (medido 2026-12-01): o ComfyUI stageia o DiT
  int8 entre RAM↔VRAM (dynamic VRAM loading), pico 7,6 GiB @1024×1024 e
  ~40-50 s por imagem — folga de ~530 MiB com o desktop inteiro. Com **jogo
  aberto** (CS2 ~2,2 GB) NÃO cabe — o gate não derruba jogos; aí só
  liberando a placa de verdade (headless) ou esperando o jogo sair.
- `./manage.sh unload` usa o mesmo endpoint `GET /unload` para liberação
  manual (fallback `docker rm -f` se o llama-swap estiver fora).
  `./manage.sh unload --hard` para também o ComfyUI (zera o contexto CUDA;
  religar com `docker start comfyui`), e `./manage.sh vram` imprime o mapa
  completo — medido 2026-12-01 (8192 MiB totais): desktop ~1,0-1,2 GiB,
  ComfyUI 104-220, reserva do driver ~320 **não liberável** (só com `rmmod
  nvidia*`, headless). Teto medido: ~6,7-6,9 GiB livres com o desktop ativo,
  ~7,6 GiB headless (`systemctl isolate multi-user.target`). Orçamento do
  modelo: ~6 GiB — ver a tabela de modelos no `AGENTS.md`.
- O "aborted" no log do llama-swap durante carga de modelo é esperado se
  algo chamar `/unload` no meio de um health check — o gate por VRAM evita
  isso no fluxo normal.


---

## Serving — llama-swap (serviço do compose)

O llama-swap é um binário em `bin/llama-swap` (instalado por
`./llama-swap/install.sh`) que roda **dentro de um container** desde
2026-11-16 (`docker-compose.yml` → serviço `llama-swap`). Para cada modelo
requerido ele executa o `cmd` da entry (um `docker run --rm --name
ls-<Modelo> ...`), aguarda o health check e roteia a API; ao trocar de
modelo, o container anterior é encerrado (`cmdStop: docker rm -f
ls-<Modelo>`) — **só 1 modelo carregado por vez**, descarregado também após
`ttl: 300` s ocioso.

Como o proxy virou container:

- **Imagem**: `docker:cli` (só o CLI do Docker, sem daemon). O binário é Go
  estático e entra por bind do repo — não há imagem própria para rebuildar a
  cada `install.sh`.
- **Socket**: `/var/run/docker.sock` montado r/w — é o mecanismo pelo qual
  ele dispara os containers de modelo (primeiro container do stack, além do
  `openwa-docker-proxy`, com acesso ao socket).
- **Rede**: `network_mode: host`, para o bind em `127.0.0.1:8081` valer no
  host e ser alcançado por webui/terminal/hermes (todos em rede host).
- **Mount crítico**: o repo é montado em `/home/jocic/oraculo` (MESMO
  caminho do host) e `working_dir` aponta para ele. Os mounts relativos do
  config (`-v ./models:/models`, `-v ./data/llama-pdcache:/kvcache`) são
  resolvidos pelo CLI contra esse CWD e o daemon aplica o caminho do HOST —
  sem essa simetria os GGUFs não aparecem nos containers de modelo.
- **Entrypoint**: `llama-swap/entrypoint.sh` remove containers `ls-*`
  órfãos (rodando **ou parados**) antes de subir — eles são **irmãos**, não
  filhos: sobrevivem a crash/SIGKILL do proxy e bloqueariam a carga seguinte
  por conflito de nome — e faz `exec` no binário, para que o SIGTERM do
  `docker stop` chegue ao PID 1 e o shutdown seja limpo.
- **Boot**: `restart: unless-stopped` + `docker.service` enabled → o proxy
  sobe sozinho ao ligar o PC (não precisa mais `./manage.sh start`).
- **Logs**: `docker logs llama-swap` / `./manage.sh logs` (antes eram
  `logs/llama-swap.log` + pidfile do processo de host).
- **Engines**: imagem stock `ghcr.io/ggml-org/llama.cpp:full-cuda` (macro
  `docker-stock`) e imagens locais do fork PrismML
  `llama.cpp-prismml:latest` (build em `engines/llama.cpp-prismml/`, commit
  pinado `84445367f` — **nunca stock** para Bonsai) e do fork bonsai-ada
  `llama.cpp-bonsai-ada:latest` (`engines/llama.cpp-bonsai-ada/`).
- **Monte**: os containers de modelo montam `./models:/models` (mesmo monte
  do antigo serviço); o `models.ini` não é mais montado em lugar nenhum —
  os parâmetros vivem em `llama-swap/config.yaml`.
- **Portas**: os containers publicam apenas no loopback (`127.0.0.1:${PORT}`,
  tipicamente `:58xx`); o único ponto de entrada é o proxy em `:8081`.
- **Posicionamento**: stack para **1 usuário por vez** (`-np 1` default;
  `np>1` só como exceção comentada no config).

Detalhes de entries/parâmetros: [`llama-swap/config.yaml`](llama-swap/config.yaml) e seção llama-swap do [`AGENTS.md`](AGENTS.md).

### Redes

```
┌─────────────────────────────────────────────────────────────────┐
│  Host                                                            │
│   llama-swap (container, 127.0.0.1:8081) — network_mode: host    │
│   open-webui (8080, network_mode: host)                          │
│   containers efêmeros ls-<Modelo> (127.0.0.1:58xx→8080)          │
│     ↑ criados/destruídos pelo llama-swap (fora do compose)       │
│   searxng (8888) · open-terminal (8000) · 9router (20128)         │
│     — bridge, só localhost                                        │
└─────────────────────────────────────────────────────────────────┘
┌─────────────────────────────────────────────────────────────────┐
│  openwa-network      ←→  openwa + openwa-docker-proxy            │
│  openwa-internal-docker (internal: true, sem saída externa)      │
└─────────────────────────────────────────────────────────────────┘
```

---

## Gerenciamento

### Docker Compose (stack)

```bash
# Subir todos os serviços (inclui o llama-swap)
docker compose up -d

# Parar os serviços auxiliares (llama-swap fica de fora se você usar o manage.sh)
docker compose stop open-webui open-terminal searxng comfyui \
  mcp-playwright mcp-memory mcp-comfyui 9router openwa openwa-docker-proxy

# Parar e remover volumes (CUIDADO: perde dados)
docker compose down -v

# Ver status
docker compose ps

# Ver logs
docker compose logs -f

# Reiniciar serviço específico
docker compose restart open-webui
```

### Script de gerenciamento (llama-swap + serviços)

```bash
./manage.sh start     # sobe llama-swap + serviços (docker compose up -d)
./manage.sh stop      # para tudo (llama-swap + auxiliares) e limpa ls-* órfãos
./manage.sh restart   # para e inicia de novo
./manage.sh status    # container llama-swap + docker compose ps
./manage.sh logs      # logs do proxy em tempo real (docker logs -f llama-swap)
./manage.sh swap {start|stop|restart}    # só o llama-swap
./manage.sh services {start|stop}        # só os serviços auxiliares
```

> O stack inteiro (llama-swap incluído) sobe sozinho no boot, graças ao
> `restart: always/unless-stopped` de cada serviço + `docker.service`
> enabled. O `./manage.sh start` é necessário apenas depois de um `stop`
> manual.

---

## API OpenAI-Compatible

A API é exposta pelo proxy llama-swap em `127.0.0.1:8081`; o roteamento para
o container do modelo é transparente para o cliente.

### Endpoints

| Endpoint | Método | Descrição |
|----------|--------|-----------|
| `/v1/models` | GET | Lista as entries configuradas no `llama-swap/config.yaml` |
| `/v1/chat/completions` | POST | Chat / geração de texto (carrega/swap o modelo solicitado) |
| `/v1/embeddings` | POST | Embeddings |

### Exemplos

```bash
# Listar modelos
curl http://localhost:8081/v1/models

# Chat
curl http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "Qwen3.6_35B_Code",
    "messages": [{"role": "user", "content": "Olá!"}],
    "temperature": 0.7
  }'
```

### Usar com biblioteca OpenAI (Python)

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:8081/v1",
    api_key="llama-cpp-local"
)

response = client.chat.completions.create(
    model="Qwen3.6_35B_General",
    messages=[{"role": "user", "content": "Teste"}],
    temperature=0.7
)
print(response.choices[0].message.content)
```

---

## Gerenciar Modelos

O llama-swap mantém **1 modelo carregado por vez** (como o antigo
`--models-max 1`), mas o swap é **automático por request**: pedir outro
`model` descarrega o anterior e sobe o novo. Não existem mais os endpoints
`load_model`/`unload_model` do serviço antigo, nem `models.ini` para editar —
os parâmetros de cada modelo vivem em [`llama-swap/config.yaml`](llama-swap/config.yaml)
(entries `cmd`/`cmdStop`/`ttl`).

Para adicionar um modelo novo: baixar o GGUF (guia em
[`models/MODELS_INSTALL.md`](models/MODELS_INSTALL.md)), criar a entry no
config e `./manage.sh restart`.

---

## Open WebUI

Acessar a interface web em **http://localhost:8080**.

Primeiro acesso: criar conta de administrador. O Open WebUI já vem configurado para conectar ao proxy llama-swap automaticamente.

Para adicionar outros backends de API, ir em **Settings → Connections → OpenAI API** e configurar:

| Campo | Valor |
|-------|-------|
| API Base URL | `http://localhost:8081/v1` |
| API Key | `llama-cpp-local` |

---

## Estrutura de Dados

```
oraculo/
├── data/                     # Estado dos serviços (gitignored): open-webui/,
│   ├── open-terminal/, openwa/, 9router/, comfyui/ (caches)
├── models/                   # Modelos GGUF (montados nos containers efêmeros)
│   ├── .../
│   ├── models.ini            # HISTÓRICO (desativado) — parâmetros migraram p/ config.yaml
│   └── MODELS_INSTALL.md     # Guia de instalação de modelos
│
├── llama-swap/
│   ├── install.sh            # instala o binário de release em bin/
│   ├── entrypoint.sh         # wrapper do container: limpa ls-* órfãos + exec do proxy
│   └── config.yaml           # entries dos modelos (fonte da verdade)
├── bin/llama-swap            # binário (gitignored), montado no container do proxy
├── logs/                     # logs de scripts de host (hermes-gate, gitignored);
│                             # o llama-swap agora loga em stdout (docker logs)
├── engines/llama.cpp-prismml/# engine Docker dedicada do fork PrismML (Bonsai)
│
├── data/                     # Estado dos serviços (gitignored): open-webui/,
│   ├── open-terminal/, openwa/, 9router/, comfyui/ (caches),
│   └── searxng/              # settings.yml do SearXNG (formats json p/ Open WebUI)
│
├── docker-compose.yml        # Serviços auxiliares (sem llama-cpp)
├── manage.sh                 # Script de gerenciamento do llama-swap
├── .env                      # Variáveis de ambiente
├── DOCKER.md                 # Documentação Docker
└── README.md                 # Guia rápido de uso
```

---

## Backup

```bash
# Backup da config de serving (entries/parâmetros)
tar -czf llama-swap-config-backup.tar.gz llama-swap/config.yaml

# Backup do Open WebUI
docker exec open-webui tar -czf /tmp/openwebui-backup.tar.gz /app/backend/data

# Restaurar
tar -xzf llama-swap-config-backup.tar.gz
```

---

## Troubleshooting

### GPU não é reconhecida

```bash
# Verificar NVIDIA Container Toolkit
docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi

# Verificar se o container do modelo em curso tem acesso à GPU
docker inspect ls-<Modelo> | grep -A5 GPU
```

### Modelo não carrega

```bash
# Verificar se o arquivo .gguf existe em models/ (montado em /models)
ls -la models/<dir-do-modelo>/

# Ver o log do proxy (swap, health checks, erros de carga)
docker logs --tail 50 llama-swap

# Ver o log do container do modelo (enquanto Up)
docker logs ls-<Modelo>
```

### Falha intermitente `exit 125` na primeira carga após restart

Flake **recorrente** documentado na validação e2e (task 007 do plano
llama-swap-multi-engine): após `./manage.sh start`, a primeira carga de um
modelo falha às vezes com `upstream command exited prematurely` (o
`docker run` do llama-swap sai com `code=125`); visto entre sessões em
`bonsai-27b`, `Gemma4_12B`. Em parte das ocorrências o
retry/health-check seguinte recupera sozinho; nas demais, o sucesso só vem em
sessão posterior. **Causa indeterminada** — a hipótese de container órfão
(conflito de nome `ls-<Modelo>`) foi enfraquecida pelo log: o start já roda
`docker rm -f ls-<Modelo>` antes do `docker run` e mesmo assim houve
`exit 125`. Workaround: repetir o request ou `./manage.sh restart`; se
houver container órfão manual, `docker rm -f ls-<Modelo>`. Ao reproduzir,
capturar stderr do `docker run` / `docker events` (follow-up do plano).

### Storage cheio

```bash
# Verificar uso
du -sh models/*/

# Limpar modelos não usados
rm -rf models/NOME_DO_MODELO/
```

### Logs

```bash
# Logs do proxy llama-swap (e dos modelos: cada container efêmero)
./manage.sh logs            # = docker logs -f --tail 200 llama-swap
docker logs ls-<Modelo>

# Logs do open-webui
docker logs open-webui
```

### Busca web não funciona no Open WebUI

```bash
# Verificar se o SearXNG responde com JSON
curl "http://localhost:8888/search?q=teste&format=json"

# Se der 403, conferir se settings.yml tem formats: [html, json]
cat data/searxng/settings.yml
```

### Open Terminal não conecta

```bash
# Verificar se está rodando
docker compose ps open-terminal

# Testar health
docker exec open-webui curl -s http://localhost:8000/health

# Ver a API key (se esqueceu)
docker logs open-terminal | grep -i "api key"
```

### Open WebUI não conecta ao llama-swap

```bash
# Verificar se o proxy está rodando (container llama-swap)
./manage.sh status

# Verificar se a API está respondendo
curl http://localhost:8081/v1/models

# Verificar conexão do open-webui para o proxy
docker exec open-webui curl -s http://localhost:8081/v1/models

# Reiniciar o open-webui
docker restart open-webui
```
