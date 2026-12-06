# oraculo — instruções para agentes

Servidor local de LLMs: **llama-swap** (proxy multi-engine em `127.0.0.1:8081`,
sobe um container Docker efêmero de llama.cpp por modelo sob demanda) +
**Open WebUI** (`:8080`) + Open Terminal (`:8000`), SearXNG (`:8888`), OpenWa
(`:2785`). Hardware alvo: **RTX 3060 Ti 8 GB** (GA104, compute 8.6, 8192 MiB —
GPU **compartilhada** com o desktop pessoal; **troca de placa em 2026-12-01,
antes RTX 3060 12 GB/GA106**) + 64 GB RAM (upgrade 2026-11-12, antes 32) + NVMe.

> **ORÇAMENTO DE VRAM vigente (2026-12-01): o processo do modelo tem de caber
> em ~6 GiB.** O desktop ocupa ~1,0-1,2 GiB medidos (Hyprland + firefox +
> steam + 6 kitty + easyeffects + contexto CUDA do ComfyUI ~105) e a reserva
> do driver ~0,3 GiB; sobram ~6,7 GiB livres com tudo quitado, e trabalhamos
> com ~0,7 GiB de folga. Toda entry do `config.yaml` foi re-medida nesse
> envelope por carga real (tabela na seção "Troca de placa"). Consequência
> dura: **densos 9-12B em Q4 (pesos 5,0-6,4 GiB) não cabem mais** e os MoE
> grandes só rodam com TODOS os experts na RAM (`-ncmoe` alto).

**GPU unlock (2026-10-24; revalidar na 3060 Ti)**: kmod `gpu-unlock` 1.0.0
(Zagitta/gpu-unlock, pacotes Arch `gpu-unlock-dkms` + `gpu-unlock-firmware` em
`/home/jocic/gpu-unlock`) habilita a taxa plena de BF16 tensor da família
ampere consumer (estilo profissional) ANTES do driver NVIDIA bindar (roda no
initramfs; opt-in via cmdline `gpu_unlock.targets=all` na entry systemd-boot
`cachyos-unlock.conf`). **Medições abaixo foram feitas na GA106 (3060 12 GB),
que saiu da máquina em 2026-12-01** — a placa atual é GA104 (3060 Ti); o kmod
segue ativo (o alvo é `all`) mas o número de BF16 da GA104 **não foi
re-medido**: trate 47 TFLOPS como valor da placa antiga. Na GA106 medido:
BF16 GEMM 8192³ FP32-accum 47 TFLOPS (stock travado ~25 — metade do FP16).
Ganho esperado: prefill de modelos DENSOS e ComfyUI/DiT; NÃO muda prefill das
entries MoE `-ncmoe` (gargalo é streaming de pesos da RAM, regra 7) nem decode
(banda de memória).
ATENÇÃO: o drop-in `/etc/mkinitcpio.conf.d/zz-gpu-unlock.conf` foi editado
localmente para remover o sufixo `?` do nome do módulo — com `?`, o
systemd-modules-load do initramfs falha a achar `gpu_unlock?` (hook `systemd`
do mkinitcpio escreve MODULES verbatim) e o unlock não roda. Se atualizar o
pacote, reaplicar o sed. `default @saved` no loader.conf memoriza a entry do
boot anterior.

**Imagem stock (2026-11-17)**: `ghcr.io/ggml-org/llama.cpp:full-cuda`
build **12464**, commit **`d3c3e242c`** (1.0.0-dev; antes 12063/`2cbca389f`).
**ATENÇÃO (2026-12-04)**: o pull da tag flutuante trouxe o build 12949/
`ee4671584` (02/12) — que é PRÉ-Qwen4 (o suporte #33626 foi mergeado 03/12
18:18) e recusa o GGUF do Qwen4 com `unknown pre-tokenizer type: 'qwen4'`.
A imagem oficial acompanha o master COM ATRASO — para modelo recém-mergeado,
usar a engine local `llama.cpp-stock` (vanilla, pinada no master) ou a
pdcache repinada.
**Engine pdcache repinada A DESSE commit (2026-11-21)**: `19bc41dbb`
(master de 2026-11-21 — arch `inkling2_loop` do Inkling 2 Mini #32694 +
fix dos scales do loop #32704; patch pdcache RE-PORTADO — o master novo
refatorou `update_slot` → `server_slot::prompt_save`, ganhou handling de
LoRA no prompt cache (`lora_should_clear_cache`/`are_lora_equal`), e o
patch ganhou `lora_tag` no guard dos snapshots `.centry` (formato v4) p/ o
cache de disco compartilhado entre entries com e sem LoRA). **RE-PIN
2026-12-04 → `59b716523`** (master de 03/12 — suporte Qwen4 #33626; patch
re-portado de novo: o master refatorou `server_prompt_cache::load` →
`find_better()`, o re-port movou o lookup de disco para antes do
find_better e a seleção RAM ficou checkpoint-aware dentro dele; validado
e2e no Qwen4: unload → `prompt_n` 4 de 1417). DIVERGÊNCIA
DELIBERADA: a imagem oficial 12602/`418fe97b5` NÃO tem o fix #32704
(9 commits atrás) — quem precisar dos quants unsloth NVFP4 do Inkling usa
a engine pdcache (19bc41dbb); a stock 12464 segue nas entries `docker-stock`
(LFM3_Omni_2B). PrismML repinado ao novo tip do branch
`prism` (`3f035ba66`, 2026-11-16). Bonsai-ada inalterado (`2cadbfb6` segue tip).
**ATENÇÃO builds locais**: a UI web "latest" do bucket ggml-org não passa mais
na validação do `ui-assets.cmake` (asset `workbox[hash].js` removido do bucket)
e quebra QUALQUER build de engine — fix nas duas engines locais:
`-DLLAMA_UI_HF_BUCKET=invalid/sem-ui` aciona o fallback oficial "building
without an embedded UI" (irrelevante: serving é por API). Fingerprint:
`b1-d3c3e24` (stock/pdcache), `b1-3f035ba` não existe — prism reporta
`0.7.0-dev (build 1, commit 3f035ba)`.
**Cache de experts MoE em VRAM (`--moe-cache-mib`, merged 2026-10-07 + SLRU
10-19) — VALE APENAS com cobertura alta de VRAM.** Rejeitado no regime antigo
(experts parcialmente na GPU, pouca folga): A/B 2026-11-03 no Qwen3.6 ncmoe 32
(ctx 8k): OFF 36,7 t/s → ON 1024 MiB 31,1 (-15%) → ON 256 MiB 19,4 (-47%) —
quanto menor o budget, pior (thrash); idem Hauhau 2026-10-26 (-21%).
**Porém com TODOS os experts na RAM + budget grande a conta inverte** (mesmo
A/B, ncmoe 99): + cache 6144 MiB → 48,3 t/s (+32%; 55-56 com MTP). Regra
prática: só usar quando os pesos GPU-residentes do modelo forem pequenos o
suficiente para o cache cobrir uma fração relevante dos experts (≥20-30%);
em serving @131k o budget tem de ser reduzido (4096 no Qwen3.6 — 6144 não
cabe). Pilotado na entry `Qwen3.6_35B_A3B` (ver tabela); outras entries
SmallMoE exigem validação individual de VRAM/RAM antes de replicar.
O PR alternativo por slots (`--moe-expert-cache`, ggml-org#27861) segue
DRAFT/não-mesclado — não usar.

**Regra do repo**: toda mudança deve ser refletida na documentação —
`docker-compose.yml` → `DOCKER.md`; `llama-swap/config.yaml` ou modelos →
`AGENTS.md`; `manage.sh`/fluxo de uso → `README.md`; requisitos → `README.md`.

---

## Comandos essenciais

```bash
./manage.sh start|stop|restart|status   # controle manual do stack (llama-swap + compose)
./manage.sh swap|services start|stop    # controle fino: só o proxy, ou só o compose
./manage.sh logs                        # log do proxy (docker logs -f llama-swap)
docker logs ls-<Modelo>                 # log do container do modelo carregado

# Testar modelo (o primeiro request dispara a carga; swap automático entre modelos)
curl -s http://localhost:8081/v1/models
curl -s http://localhost:8081/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model":"<Entry>","messages":[{"role":"user","content":"oi"}],"max_tokens":50}'
# timings no response: prompt_per_token_ms, predicted_per_token_ms, draft_n_accepted

# Descoberta automática de modelos (escaneia models/ + Strata-data, cruza com
# o config: entries vivas/quebradas, o que usa cada GGUF, órfãos)
./manage.sh models            # [--json] p/ machine-readable
```

Após editar `llama-swap/config.yaml`: `./manage.sh restart` (o config é
montado por bind — o container relê no start, sem rebuild de imagem). Não há
load/unload manual — apontar o request para outro `model` faz o swap
(`docker rm -f ls-<Anterior>`); descarrega sozinho após 5 min ocioso (`ttl: 300`).

**Boot**: llama-swap é container do compose desde 2026-11-16
(`restart: unless-stopped`) — sobe SOZINHO no boot junto com o
`docker.service` (enabled), como os serviços auxiliares. `./manage.sh start`
só é necessário após um `stop` manual (o que foi parado na mão não volta).
**Exceção (2026-10-30)**: as entries sem pdcache (PrismML/bonsai-ada) usam
`ttl: 0` — nunca saem por ociosidade; unload é só manual, por swap de outro
modelo ou pela liberação do gpu-shim antes da geração de imagem (regra 8).
O KV do slot fica residente até o `docker rm -f`.

---

## Arquitetura

- **`llama-swap/config.yaml` é a FONTE DA VERDADE** dos parâmetros de cada
  modelo (17 entries em 2026-12-06: 12 stock/pdcache + 3 Strata + 2 PrismML;
  inclui a `Qwen4_35B_A3B_Uncensored` (LoRA) e a `Qwen4_35B_A3B_ISTA_IQ3_XXS`
  em avaliação).
  `models/models.ini` é HISTÓRICO desativado — nada o lê.
  **Convenção de contexto** (VRAM validada por carga real, display idle):
  entry SEM sufixo = **128k** (floor, `-c 131072`), viabilizado pelo KV
  quantizado `-ctk q4_0 -ctv q4_0` (regra 10; q5_1 até 2026-10-26); modelo que não alcança 128k
  é REMOVIDO do zoo (política 2026-10-26; precedente: K2-Horizon 40k).
  Com jogos no desktop
  (1,8+ GB VRAM) as entries de MoE híbrido podem OOM.
- Macros no config: `docker-stock` (imagem oficial
  `ghcr.io/ggml-org/llama.cpp:full-cuda`, entrypoint `/app/llama-server`),
  `docker-prismml` (imagem local, entrypoint
  `/usr/local/bin/llama-server`), `docker-stop`.
- **O llama-swap roda como CONTAINER do compose** (`docker-compose.yml` →
  serviço `llama-swap`, imagem `docker:cli` + binário Go estático montado de
  `bin/llama-swap`; antes era processo de HOST com `nohup`/pidfile, até
  2026-11-16). Precisa de `/var/run/docker.sock` (é ele quem dispara os
  containers de modelo) e `network_mode: host` (bind em `127.0.0.1:8081` +
  alcance pelos serviços, que também usam rede host). O repo é montado no
  **MESMO caminho absoluto** do host com `working_dir` apontando para ele —
  é isso que faz os mounts relativos do config (`-v ./models`,
  `-v ./data/llama-pdcache`) resolverem para caminhos do HOST; sem essa
  simetria os GGUFs não aparecem. `llama-swap/entrypoint.sh` limpa
  containers `ls-*` órfãos (rodando ou parados) antes de subir (os modelos
  são IRMÃOS, não filhos: sobrevivem a crash/SIGKILL do proxy e bloqueiam a
  carga seguinte por conflito de nome) e faz `exec` para o SIGTERM do
  `docker stop` chegar ao PID 1. Logs: `docker logs llama-swap` /
  `./manage.sh logs`.
- **O llama-swap NÃO executa o cmd via shell (shlex)**: nada de `;`, pipes ou
  redirects no `cmd` — um único comando por entry.
- Engines dedicadas vivem em `engines/<fork>/` (Dockerfile + build.sh),
  clonando o fork **pinado em commit** (o build falha se HEAD ≠ pin):
  - `engines/llama.cpp-prismml/` — MULTI-PIN (2026-11-24): `build.sh` aceita
    o commit como argumento. Default/`:latest` = `3f035ba66` (usado pelos
    bonsai-9b); `build.sh d7b2896...` = release `prism-b12128-d7b2896`,
    tag `d7b289683` (macro `docker-prismml-b25`, Bonsai 2.5 27B — os pins
    anteriores não conhecem a 2.5). Sem reponto do `:latest`
  - `engines/llama.cpp-pdcache/` — master ggml-org pinado no MESMO commit da
    imagem stock em uso + patch de prompt disk cache portado do fork
    qqkzlm (regra 9; a base `prism` original do fork tem prefill de MoE na
    CPU 20x mais lento — ver Dockerfile)
  - `engines/llama.cpp-stock/` — master ggml-org VANILLA (SEM patch),
    criada 2026-12-04 pinada em `59b716523` (suporte Qwen4 #33626): existe
    porque a imagem oficial `:full-cuda` acompanha o master com ATRASO
    (em 04/12 o pull ainda entregava o commit de 02/12, pré-Qwen4, e a
    build recusava o GGUF do Qwen4). Uso: entry de modelo recém-mergeado
    sem o patch de pdcache e A/B de features novas do master.
    Fingerprint: `b1-59b7165`.
  - `engines/llama.cpp-bonsai-ada/` — commit `2cadbfb64` (branch
    `bonsai-q8-product` de professorpalmer/llama.cpp-ada-ternary; =
    PrismML `adfffbe` + a pilha de 71 patches do projeto
    bonsai-ada-surgery). Supersetch da prismml: KV tiered
    (`--kv-vram-cells`), FA lê q4_0/q8_0/q3_0 K/V in place, MTP
    self-draft + lookup n-gram, harness-proofing de reasoning.
  - Verificar engine em runtime: `system_fingerprint` nos responses
    (`b1-8444536` PrismML, `b1-2cadbfb` bonsai-ada).
- Instalar modelo novo: guia em `models/MODELS_INSTALL.md`
  (`hf download ... --local-dir models/<Dir>` + entry no config + restart).

---

## Regras duras (erros que já custaram horas)

1. **NUNCA servir Bonsai 2 com a imagem stock.**
   - Bonsai (ternários PTQ1_0/PQ2_0): kernels só no fork PrismML; stock recusa
     ou carrega como Q2_0 legacy gerando lixo.
2. **MoE híbrido exige `--load-mode none`** nas entries com `-ncmoe`. Com
   mmap + overrides de tensor para CPU o decode desaba silenciosamente
   (medido: Xing 1,2→12,5 tok/s; Qwen3.6 MTP 1,3→27-33 tok/s). O loader
   avisa: `tensor overrides to CPU are used with mmap enabled`.
   **EXCEÇÃO (2026-11-12): `Qwen3.8_Flash_Next_IQ3_S`** — usa `-lm mmap
   --lazy-mode on` sem `--load-mode none` porque o shard 2 (tabela n-gram
   PLE, 28,8 GB) exige mmap lazy; load none copiaria ~81 GB p/ RAM → OOM.
   Decode validado em ~20 t/s (sem colapso): o page cache dos 64 GB de RAM
   segura o shard 1 inteiro residente; se o decode desabar após pressão de
   memória, qualquer leitura re-aquece o cache (ou considerar
   `-lm mmap+mlock`).
3. **A GPU é compartilhada com o desktop/jogos — e desde 2026-12-01 a folga
   é de ~0,5-0,7 GiB, não mais de ~2 GiB.** Antes de diagnosticar
   `exit 125`/falha de carga, rode `nvidia-smi`: um jogo pode estar ocupando
   1-2 GB (causa real já observada: OOM de compute buffer, não flake do
   daemon). Display Hyprland/Wayland ocupa ~1,0-1,2 GiB em idle com o
   desktop normal. **Com jogo/Steam rodando, espere OOM nas entries mais
   apertadas** (`Strata_IQ3_XXS` com 7588 MiB de pico é a primeira a cair);
   a válvula é `./manage.sh unload`/`unload --hard` ou usar uma entry menor
   (`bonsai-9b`, `LFM3_Omni_2B`, `LFM2.5_24B_A2B_2G`).
4. **Flake real `exit 125`** também existe (transiente na primeira carga após
   restart, múltiplos modelos/sessões): retry do request ou `./manage.sh
   restart` resolve. Capturar stderr de `docker run`/`docker events` na
   próxima ocorrência para provar a causa.
5. **Speculative decoding MTP self-draft** (GGUFs com tensors `nextn`
   embutidos — Qwen3.6-MTP, Saluki, Ornith-MTP): usar `--spec-type draft-mtp`
   **sem** `--model-draft`; nesse modo `-ctkd/-ctvd` NÃO afetam a aceitação
   (medido: idêntico com q8_0 vs f16) — o draft consome o estado residual do
   target, não cache próprio. Para drafts separados (Gemma MTP, DFlash) usar
   `--model-draft` + `-ctkd f16 -ctvd f16` (quantizar KV do draft derruba a
   aceitação). Medições (Gemma4_12B, 2 prompts): **temperatura NÃO afeta a
   aceitação do draft** (0,46-0,48 em temp 0.0/0.6/1.0 — hipótese refutada);
   o que afeta é `--spec-draft-n-max`: sweet spot 3-4, acima de 6 a
   aceitação por draft colapsa e o tok/s cai (~60% do pico em n=8).
 6. Open WebUI: `WEBSEARCH_ENGINE`, `SEARXNG_QUERY_URL`,
    `TERMINAL_SERVER_CONNECTIONS` e `TOOL_SERVER_CONNECTIONS` são persistidos
    no `webui.db` na primeira inicialização — **o banco tem precedência sobre
    o env** depois disso (registrar MCP = escrever na chave
    `tool_server.connections` do banco, não no compose). SearXNG precisa de
    `formats: [html, json]` no `data/searxng/settings.yml`.
 7. **Prefill de MoE com experts na CPU é dominado por streaming de pesos —
    ubatch maior amortiza a re-leitura de experts; o batch é irrelevante.**
    Medido 2026-10-11 (Qwen3.6_35B_Code, prompt 5,6k tok, display idle):
    ub512→400 tok/s; ub1024→594; ub2048→865-909; ub4096 abortava a carga.
    Motivo: com `-ncmoe`, cada ubatch relê os pesos dos experts na RAM.
    Nota: KV do Qwen3.6 é pequeno (só 10/41 camadas têm KV; 2 heads × 256 →
    ~10,6 KiB/tok em q8_0) — o gargalo é FFN de experts, não attention.
    **Calibração automática 2026-10-26** (`benchmarks/calibrate.sh`, prompt
    8k e2e, build 11804, gpu-unlock ATIVO — números absolutos ~+50% vs
    2026-10-11): o ubatch domina e o batch não (b4096 vs b8192 no mesmo ub
    = ruído; `-b 8192` continua sem ajudar). Sem draft: ub1024→~1016-1065,
    ub2048→~1281-1385, ub4096→~1300-1627 (Flint 1305, MiniCPM 1627, Qwen
    sem draft 1585). COM draft MTP (Qwen Code): ub2048→1288 OK na imagem
    stock (11849 MiB) mas **estoura na receita completa de serving**
    (pdcache/sleep/checkpoints): `cublasGemmEx internal operation failed`
    no 1º request, reproduzível — a receita completa tem ~350-400 MiB a
    mais de pegada. **Lições**: (a) calibrar SEMPRE com `CAL_EXTRA_FLAGS`
    da receita real e validar o vencedor com carga no llama-swap antes de
    aplicar; (b) sem draft MTP, `ub 4096` cabe e vence. Aplicado
    2026-10-26: `ub 4096` em Flint_40B (prefill ~1097→1300, VRAM serving
    10567 MiB) e MiniCPM-V_4.7_35B (~1383→1619, VRAM 10359 MiB);
    Qwen3.6_35B_Code MANTÉM `ub 1024` (ub2048 + draft não cabe nesta
    build);
 8. **Geração de imagem (ComfyUI) e inferência de LLM dividem a mesma VRAM —
    liberação bidirecional automática.** O ComfyUI
    (yanwk/comfyui-boot, porta 8188 via gpu-shim; núcleo em 127.0.0.1:8189)
    roda com `--disable-smart-memory`: ao fim de cada geração os pesos
    voltam para RAM e a VRAM cai para o piso do runtime CUDA (~200-300 MiB
    de contexto + cuBLAS/cuDNN; `POST /free` com `free_memory:true` NÃO
    derruba esse piso — medido 2026-10-19; só matar o processo zeraria, ao
    custo de restart do torch ~10-20 s). No caminho de geração
    (Open WebUI/API e, desde 2026-10-20, o POST /prompt da UI nativa no
    navegador; polling GET da UI nunca descarrega), o gpu-shim
    (`comfyui/user-scripts/gpu-shim.py`, rodando dentro do container via
    pre-start.sh) avalia a VRAM livre e, se < 8 GiB, faz `POST /free` no
    ComfyUI (flush do caching allocator/fragmentação) e chama
    `GET :8081/unload` do llama-swap (síncrono) antes de repassar o request.
    `./manage.sh unload` usa o mesmo endpoint. Sem isso a carga do LLM ou
    do DiT dá OOM de compute buffer (`VRAM grow failed` no log do ComfyUI =
    DiT carregou com LLM residente). Desde 2026-10-18 o LLM costuma já estar
    DORMINDO no fluxo típico (regra 9, sleep aos 180 s de idle) — o unload
    fica como fallback para o uso < 3 min antes da imagem.
    **Mapa da VRAM (MEDIDO 2026-12-01 na 3060 Ti, GPU idle, 8192 MiB
     totais)**: desktop (Hyprland 56 + firefox 123-241 + steam ~100 + 6 kitty
     ~230 + easyeffects 49 + python ~132) ~1,0-1,2 GiB · ComfyUI **104-220**
     de contexto CUDA — `POST /free` com `free_memory:true` devolve pesos ao
     allocator mas **não derruba esse piso** (A/B: 1070→1070 MiB); só
     `docker stop comfyui` zera (~-105 MiB medidos) · sobra com tudo quitado:
     **~6,7 GiB livres** (`nvidia-smi` idem: 1147 used / 6712 free em
     2026-12-01). É esse o número que fixa o orçamento de ~6 GiB do modelo.
     Piso do processo do llama-server (contexto CUDA + cuBLAS + queue) é
     ~250-300 MiB — não dá para contar com ele. `./manage.sh vram` imprime o
     mapa (total/usado/livre + todos os processos via `nvidia-smi pmon`,
     inclui gráficos, que `--query-compute-apps` omite) e
     `./manage.sh unload --hard` = unload do LLM + para o ComfyUI (religar
     com `docker start comfyui` ou `./manage.sh services start`).
     **8 GiB inteiros NÃO são alcançáveis com o driver carregado**: o
     ~1,1 GiB do desktop só sai parando a sessão gráfica
     (`systemctl isolate multi-user.target`, exige TTY/SSH) e os ~320 MiB
     do driver só com `rmmod nvidia_uvm nvidia_drm nvidia_modeset nvidia`
     (headless). Teto prático: **~6,7-6,9 GiB livres** com desktop ativo e
     **~7,6 GiB** headless.
     **Geração de imagem nesta placa (MEDIDO 2026-12-01 — funciona!)**: o
     pico do Qwen-Image 2.1 Turbo int8 + VAE na 3060 12 GB era ~8,3 GiB
     livres, mas o ComfyUI atual usa **dynamic VRAM loading** ("prepared for
     dynamic VRAM loading ... Staged", RAM pressure cache): os pesos são
     stageados entre RAM↔VRAM conforme o uso, então o pico caiu para
     **7,6 GiB @1024×1024** (folga ~530 MiB com o desktop inteiro). NÃO é
     preciso baixar quantização menor. O `FREE_THRESHOLD_MIB` do gpu-shim
     era 8192 (= o pico antigo) e virou inalcançável num total de 8192 MiB —
     o shim descarregava o LLM em TODA geração e esperava os 45 s; corrigido
     para **6400**. Medição e2e pelo caminho do shim (unload + POST /prompt):
     **1024×1024, 8 passos = 39-51 s** (a difusão em si é ~5 s, ~1,4 it/s —
     o resto é o TE Qwen3-VL 8B w4a8 stageado + init do grafo + VAE);
     edição (i2i) = ~54 s; 768×768 NÃO é mais rápido (~60 s, frio — o tempo
     é dominado pelo staging, não pela resolução). **GGUF Q4_K_M testado
     (unsloth, 4,2 GB, `UnetLoaderGGUF` do CCTech Suite)**: mesmo e2e
     (40-45 s) e qualidade próxima, MAS pico de VRAM 6,6 GiB (−1 GB) ao
     custo de difusão 4-5x mais lenta (2,5 s/it vs 0,6 — dequantização;
     int8 convrot tem kernel nativo). Fica em `diffusion_models/` como
     opção de folga (desktop pesado), não como default. **LoRA
     consistency a 4 passos NÃO acelera** (48,8 s e2e — staging domina).
     Limites: com **jogo aberto** (≥1,5-2 GB, que o gate não derruba) dá
     OOM; resoluções >1024 não testadas (o latente/compute cresce — testar
     antes de usar).
     **FLUX 3 Image Klein (int8 convrot, 2026-12-01) — VALIDADO e MAIS
     RÁPIDO**: 5,6B, 16 passos, TE Qwen3-VL-4B int8 (4,86 GB). Workflow
     `comfyui/workflows/flux3_klein_t2i_api.json` (UNETLoader + CLIPLoader
     type `flux3` + EmptySD3LatentImage + KSampler 16 passos cfg 1 euler
     simple). Medido e2e: **28-33 s** (difusão ~7-8 s a ~2 it/s), pico GPU
     **6,7-6,8 GiB** (−0,9 GB vs Qwen), 1º run paga ~90 s de compile do
     grafo. Qualidade conferida: texto "CAFÉ ORÁCULO" PERFEITO (o Qwen
     duplicou o O final no mesmo prompt/seed) — o Elo AA empata (1047
     Qwen vs 1039 Klein, IC ±11; benchmark da BFL usa prompt expander de
     ~10 GB que não roda local). Arquivos: `diffusion_models/flux3-image-
     klein-int8-convrot.safetensors` (5,83 GB) + `text_encoders/
     qwen3vl_4b_int8_convrot.safetensors` (4,86 GB) + `vae/flux2_vae_ae
     .safetensors` (0,34 GB), todos do mirror rootlocalghost (o repo BFL
     é gated; os "-INT8-ConvRot" do unsloth são formato llama.cpp e NÃO
     carregam no ComfyUI — não baixar). Edição multi-ref do Klein ainda
     sem workflow montado; para edição seguir no Qwen (Elo de edição
     superior: 1080 vs 1070).

 9. **KV cache NÃO sobrevive ao unload/swap — RESOLVIDO via fork pdcache
    (2026-10-17) nas entries que o suportam.** O KV cache vive no processo do
    `llama-server`: quando o llama-swap remove o container `ls-*` (unload do
    gpu-shim, swap ou `ttl: 300`), a conversa é re-prefil inteira no retorno.
    O `--slot-save-path` + `/slots/0?action=save|restore` do stock **não
    funciona** em modelos **híbridos/recorrentes e SWA** — o formato não
    serializa os context checkpoints e o servidor cai em `forcing full prompt
    re-processing` (bug ggml-org/llama.cpp#28194, ainda aberto em 2026-10-17;
    medido aqui no LFM2.5: `cache_n: 0` com LCP similarity 1.000; o patch
    `--slot-save-checkpoints` do ky095n existe no issue mas exige orquestrar
    save antes do unload E restore depois da recarga — frágil com o
    `docker rm -f` do llama-swap).
    **Solução adotada**: engine `llama.cpp-pdcache` — master do ggml-org
    (commit pinado IGUAL ao da imagem stock em uso) + patch de prompt disk
    cache portado do fork qqkzlm/llama-cpp-prompt-disk-cache (v0.1.0, commit
    `451db3b`; `engines/llama.cpp-pdcache/` + macro `docker-pdcache`):
    snapshots COMPLETOS `.centry` (tokens + estado de sequência inteiro, com
    guard de fingerprint/ctx/FA/tipos KV/build) escritos atomicamente em
    disco no fim do slot e restaurados automaticamente no próximo request
    após o (re)start — sem orquestração no gpu-shim, indiferente a SIGKILL.
    Cache em bind mount `./data/llama-pdcache` (compartilhado entre entries —
    guard descarta entradas incompatíveis). Medição do autor (Qwen3.6-35B,
    prompt agêntico 40k): prefill 151 s → 1,35 s no hit. Custo residual:
    recarga fria de pesos (10-30 s) + leitura/restauro do snapshot (~2 s, só
    no primeiro request pós-unload).
    **Por que NÃO a imagem do próprio fork**: a linhagem `prism` (PrismML)
    tem o caminho de MoE com experts na CPU NÃO otimizado — medido
    2026-10-17: prefill 21k tokens a 35→18 tok/s (vs 800 tok/s no stock)
    com -ncmoe 31 + --load-mode none, com e sem o cache ligado; o mesmo
    collapse ocorre na engine prismml 84445367f. Portanto o patch foi
    portado para o master (conflitos resolvidos à mão em arg.cpp,
    CMakeLists.txt e server-context.cpp — hunks de prefix-only descartados,
    modo desabilitado por ser inseguro em híbridos). **Validado aqui em
    2026-10-18** (Qwen3.6_35B_Code, prompt 21k, qwen35moe/GDN): após
    `docker rm -f` + re-request, `cache_n` 21213/21217 (99,98%), `prompt_n` 4,
    prefill ~0,5 s (era 33 s); snapshot `.centry` 638 MiB (escrita 730 ms,
    leitura 765 ms, restore p/ GPU 48 ms); prefill da engine no 1º request
    642 tok/s (paridade com o stock). **Rollout completo no mesmo dia**:
    todas as 12 entries base-stock usam o macro `docker-pdcache` (bonsai e
    Xing ficam nas engines dedicadas — o patch é contra o master ggml-org).
    **Correção 2026-10-18 (crashes "modelo não responde")**: o caminho de
    prompt cache (RAM e disco) serializa o estado completo da conversa
    (~47 KiB/token → 1 GB @ 21k, ~6 GB @ 128k) e o `store()` de disco fazia
    uma SEGUNDA cópia integral — com os pesos fixados na RAM (regra 2) e
    ~3-4 GB disponíveis, conversa longa = OOM killer matando o llama-server
    no meio do streaming (`read error during body copy` + `upstream process
    exited unexpectedly` no log do llama-swap; 71 ocorrências desde 2026-10-11,
    ANTES do pdcache — o spike do `prompt_save` de RAM com `--cache-ram 2048`
    já causava isso). Correções no patch: `store()` com `shared_ptr` (sem
    2ª cópia no caminho de release), guarda de `MemAvailable` antes de
    alocar/ler snapshots (store de RAM, store de disco e restore de disco —
    degrada para re-prefill com WRN no log em vez de OOM) e `--cache-ram`
    2048→1024 no macro.
    **Correção 2026-10-18b (crash multimodal)**: entradas `.centry` achataam
    o prompt para texto puro (`get_text_tokens()`) e perdem o mapa de mídia —
    restaurar uma conversa que tinha imagem/áudio quebrava o bookkeeping de
    posições e abortava o servidor (`GGML_ASSERT(has_mtmd)` em
    `push_back_placeholder`; o vazamento: turnos com mídia não criam
    checkpoints novos, mas o store carregava os antigos de turnos de texto).
    ATENÇÃO à semântica: `server_tokens.has_mtmd` fica `true` para TODO
    modelo multimodal (mmproj carregado) mesmo em requests só de texto
    (`slot.prompt.tokens.has_mtmd = mctx != nullptr`) — o teste correto de
    "mídia de verdade" é `find_next_media_chunk(0).first != nullptr`.
    Correção: prompts com mídia real não entram no cache de disco (store e
    lookup) — conversas com imagem/áudio re-prefill (o prompt cache de RAM
    as cobre na mesma sessão); conversas de texto em modelos multimodais
    continuam 100% cacheadas. Nota: o store é assíncrono pós-resposta —
    unload em menos de ~1-2 s após o fim da resposta pode perder o snapshot
    do turno (writer morto pelo `rm -f`; perda benigna, o próximo turno
    regrava). No fluxo real (gpu-shim: geração de imagem leva dezenas de
    segundos) não ocorre.
    **Sleep em vez de derrubar (2026-10-18c)**: macro pdcache com
    `--sleep-idle-seconds 180` e `ttl: 1800` nas 12 entries. Semântica do
    sleep no master: após 180 s de idle o servidor destrói contexto/modelo/KV
    E os pesos da RAM (`destroy()` — mantém só o processo/queue/CUDA-runtime,
    VRAM → ~900 MiB de display) e **acorda sozinho** no próximo request
    (`wait_until_no_sleep`), recarregando o modelo — sem churn de container,
    sem corrida com o writer do snapshot, e o /health continua 200 durante o
    sono (llama-swap não o derruba antes do ttl). O L1 de RAM do prompt cache
    NÃO sobrevive ao sleep (o disco cobre). Medido no Code (MoE 35B): wake +
    resposta completa em 31 s com `cache_n` 21213/21217 — o dominante segue
    sendo a releitura dos pesos do NVMe; para modelos com page cache quente
    (Gemma/bonsai/1B) o wake cai para ~2-4 s. Trade-off assumido: follow-up
    instantâneo só na janela de 0-180 s de idle (antes eram 300 s de ttl);
    gpu-shim continua descarregando se o modelo estiver acordado.
 10. **KV cache quantizado em TODAS as entries: `-ctk q4_0 -ctv q4_0`**
    (nos macros, desde 2026-10-27; exige `-fa on` — já padrão) e SEMPRE
    com tipo ÚNICO K=V. **K e V com tipos diferentes (ex.: q5_1/iq4_nl)
    destrói a performance nos híbridos GDN/SWA no stock** (medido
    2026-10-15, Hauhau/qwen35moe: prefill 1313→23 tok/s, decode 34→7,5
    tok/s, degrada com o contexto — validação de VRAM não pega isso;
    sempre gerar tokens suficientes). O fork Xing rejeita K≠V
    explicitamente (aceita q4_0/q4_0 — validado 2026-10-27).
    **HISTÓRICO / MUDANÇA 2026-10-27**: o default desde 2026-10-15 era
    q5_1/q5_1 (6 bpw, ~0,71× do q8_0 — compensava os 2× tokens do 128k).
    A bateria e2e de decode×contexto (24 entries, `results/ctxsweep/`)
    revelou que **o q5_1 NÃO tem kernel de flash attention dedicado**
    (só f16/bf16/q4_0/q8_0 têm) e cai no caminho genérico lento:
    decode @130k foi **2,3× menor** que q8_0 no MiniCPM 1B, **2,26×** no
    MiMo 9B, **1,27×** na Gemma4 12B e **1,19×** no Qwen3.6 (A/B controlado,
    256 tok/pt, temp 0) — e o q5_1 perde **+9-18% até em ctx vazio**.
    O mesmo sintoma no fork PrismML (issue PrismML #191, 2026-10-20) não
    era exceção: era o mesmo bug de cobertura de kernels.
    **q4_0 ≈ q8_0 em velocidade** com o MENOR footprint (0,53× do q8_0,
    0,73× do q5_1) → default geral. **q8_0** é override opcional onde a
    precisão do KV importa e houver folga (+41% de KV vs q4_0; validar
    carga por entry). Sempre que apertar VRAM, a alavanca é subir
    `-ncmoe` (mais experts na RAM, ~0,5 GB/camada no Qwen3.6), não mudar
    o KV. **Nuance 2026-11-12**: no Qwen3.6 Hauhau (KV mínimo — só 10/41 camadas
    têm KV, ~10,6 KiB/tok), q5_1/q5_1 = q4_0/q4_0 medidos e2e (decode curto
    49,9 vs 49,3 t/s; prefill @3,5k 1527 vs 1526 t/s) — o castigo do q5_1
    aparece em modelos de KV/token alto (MiniCPM/MiMo/Gemma4) e em ctx
    profundo; no A/B o log ainda mostra `no FlashAttention vector kernel
    ... q5_1-q5_1, converting to f16 (slow)`, mas o impacto é ruído nesse
    footprint. EXCEÇÕES bonsai no fork PrismML: bf16 nos 9B (medido — teto de
    performance; @192k), q4_0 nos 27B (= novo default, validado antes).

---

## Modelos (RTX 3060 Ti 8 GB — medições e2e)

**TROCA DE PLACA 2026-12-01.** Toda a tabela abaixo foi **re-medida por carga
real nesta placa** (nvidia-smi amostrado a 1 Hz, display + apps do desktop
ativos ~1,1 GiB). "VRAM" = **processo** (memória do container do modelo,
excluindo o desktop); "pico GPU" = total da placa no momento do request e é o
número que diz se sobrou folga. Orçamento: processo ≤ ~6 GiB (ver o box no
topo). Os números da 3060 12 GB continuam no git history e nas seções
históricas — **não são comparáveis**: a 3060 Ti tem 1024 MiB a menos de VRAM
mas banda maior (448 vs 360 GB/s) e clock maior, o que explica decode de MoE
com experts na CPU igual ou melhor e prefill dependente do ubatch quase
intacto.

| Entry | Engine | Ctx | Processo | Notas / tok/s medido nesta placa |
|-------|--------|-----|----------|----------------------------------|
| `Qwen3.6_35B_A3B_Hauhau_Aggressive` | stock | 131072 | 5804 MiB | Uncensored Aggressive, multimodal; **`-ncmoe 37`** (era 29; expert/camada medido = **472 MiB**), `-ub 1536` (era 2048), `--load-mode none`; **decode 43,7-44,9 t/s, prefill 1271-1327 t/s @1,6-1,9k**. No ctx longo cai como antes (MoE híbrido). ub 2048 estoura (6302 MiB); ub 1024 perde decode (40,7 t/s); ub 1536 é o joelho. SEM MTP (GGUF sem `nextn`); `--moe-cache-mib` rejeitado (1024 MiB: decode −21%) |
| `LFM2.5_24B_A2B` | stock | 131072 | 5958 MiB | LiquidAI, MoE 24B/2,45B (64 experts top-4); `-ncmoe 99` (TODOS os experts na RAM) + **`--moe-cache-mib 3584`** (era 7168 — o envelope caiu; 3584 = 27% dos 13,4 GB de experts, no joelho 20-30%); **decode 47,1-53,1 t/s, prefill 2229-2646 t/s @2-3,2k** — paridade com a 3060 12 GB (52,7/1732): o prefill até melhorou com o clock da Ti. Cache 2048 = 41,7 t/s a 4422 MiB se precisar de folga. Sem MTP; sampling temp 0.1 / top-k 50 / rep 1.05 |
| `LFM2.5_24B_A2B_Uncensored` | stock | 131072 | ~5960 MiB | MESMA receita + LoRA rank-1 AtomicChat (`--lora-scaled :1.75`, 24 MB, 52/52 sites no Q4_K_M; autor: refusals 96,3%→1,2%, MMLU 64,4→65,6). **Validado 2026-12-01: decode 41,2 t/s, prefill 2157 t/s @1,9k** (custo do LoRA ~7% no decode) |
| `LFM2.5_24B_A2B_2G` | stock | 131072 | 1822 MiB (na 3060 12 GB) | variante para PC externo de ~2 GB: `-ncmoe 40` (todos os experts ~13,3 GB na RAM; GPU só com attn/conv/GDN/embd ~615 MiB) + `-b 1024 -ub 256` + KV q4_0; janela 131k INTEIRA. Aqui rodou a **decode 40,0 t/s / prefill 687 t/s @2k** (a 3060 Ti não tem 2 GB — a entry existe para o PC alvo, onde mediu 29,5/57 no i5-9400F remoto). Continua válida e é o menor footprint do zoo |
| `Strata_Q2_0` | **Strata** (docker) | 131072 | ~6,0 GiB | Flash-Next BASE Q2_0 (ISTA-DASLab) na engine Niko1221 — **o caminho RÁPIDO do Flash-Next**: `--context 128k` (era 256k) + `--vision cpu` (era gpu). **Validado 2026-12-01 no serving: decode 69,0 t/s, prefill 815 t/s @1,6k, pico GPU 7174 MiB** (carga+resposta 36 s). 3,4-5x o decode da entry llama.cpp equivalente. Alavancas de folga: `--mtp off` (~1 GB) e `--context 64k` |
| `Strata_IQ3_XXS` | **Strata** (docker) | 131072 | ~6,4 GiB | Flash-Next BASE IQ3_XXS (mesma engine/receita, sem visão). Contexto 256k→128k em 2026-12-01. **Validado 2026-12-01 no serving: decode 56,6 t/s, prefill 717 t/s @1,6k, pico GPU 7588 MiB** (é a entry mais apertada depois da re-receita — ~600 MiB de folga com o desktop inteiro; com jogo aberto tende a OOM, regra 3). Qualidade maior que a Q2_0 ao custo de carga mais longa; pack `iq3_xxs` construído na 1ª partida |
| `Qwen3.8_Flash_Next_IQ2_0_Uncensored` | stock (pdcache) | 131072 | 5564 MiB | Flash-Next UNCENSORED: GGUFs ISTA + LoRA AtomicChat 318 MB (`--lora-scaled :1.25`, 146 sites). **`-ncmoe 49`** (era 44; experts todos na RAM, 624 MiB/camada) e **`-ub 1024`** (era 2048 — com ub 2048 o compute buffer sozinho pede 1731 MiB). **Medido: decode 13,9-14,9 t/s, prefill 320-329 t/s @1,6-2k**. Para conversa pura prefira a `Strata_Q2_0` (69 t/s) — esta existe pela uncensored |
| `Qwen3.8_Flash_Next_IQ3_XXS_Uncensored` | stock (pdcache) | 131072 | 6050 MiB | MESMA receita sobre a IQ3_XXS (`-ncmoe 49`, `-ub 512` — a IQ3_XXS tem expert de ~930 MiB e o compute cresce mais rápido). **Medido: decode 12,6-13,4 t/s, prefill 243-250 t/s @1,6-2k**. Uncensored de maior qualidade do zoo, ao custo de ser o mais lento |
| `Inkling2_Mini` | pdcache (19bc41dbb) | 131072 | 5086 MiB | Inkling 2 Mini (looped MoE 26,4B/3,4B ativos, visão nativa): `-ncmoe 99` + **`--moe-cache-mib 1024`** (era 4096; o cache é VRAM pura, 1:1). **Medido: decode 11,9 t/s, prefill 68,0 t/s @1,8k** (prefill igual ao da 3060 12 GB com cache 4096 = 69,2 → o cache maior comprava DECODE, não prefill: 14,5 t/s com 2048 a 6114 MiB). `-ub 28` fixo (salto de compute buffer em ≥32) |
| `Inkling2_Mini_Uncensored` | pdcache (19bc41dbb) | 131072 | ~5,1 GiB | MESMA receita + LoRA AtomicChat rank-1 (`--lora-scaled :1`). **Validado 2026-12-01: decode 10,5 t/s, prefill 65,3 t/s @1,8k**. A engine tem `lora_tag` no guard dos `.centry` — snapshots da base nunca restauram na uncensored |
| `bonsai-9b` | PrismML | 131072 | ~4,3 GiB | Bonsai 2 9B (denso, PTQ1_0). **MUDANÇA 2026-12-01: `-c 196608`→`131072` e KV `bf16`→`q4_0`** (em bf16 o KV pedia 6144 MiB @196k / 4096 @131k; em q4_0 fica 1152 MiB). **Medido: decode 124,3-141,5 t/s, prefill 2011-2163 t/s @1,6-2k — MELHOR que os 84 t/s em bf16@196k da 3060 12 GB** (o fork tem kernel FA dedicado p/ q4_0; o issue PrismML #191 era sobre q5_1). Se precisar de 196k, o KV q4_0 @196k (1728 MiB) ainda cabe |
| `bonsai-9b-uncensored` | PrismML | 131072 | ~4,4 GiB | MESMO GGUF + LoRA AtomicChat rank-1 (`--lora-scaled :1`, 3,2 MB). Mesma receita adaptada (KV q4_0 @131k). **Validado: decode 132,0 t/s, prefill 2111 t/s @1,6k** |
| `LFM3_Omni_2B` | stock | 131072 | ~1,2 GiB | LFM3-Omni-2B (LiquidAI, omni-modal edge: texto+imagem+vídeo+áudio IN). **Medido: decode 239,2 t/s, prefill 7833 t/s @2k, pico GPU 2290 MiB** — a menor pegada do zoo, intacta na placa nova. NON-REASONING (`--reasoning off`, temp 0). Único usuário do macro `docker-stock` |
| `Qwen4_35B_A3B` | pdcache (59b716523) | 131072 | ~6,45 GiB | Qwen4-35B-A3B (Alibaba, 2026-12-03; MoE 35B/3B, arch `qwen4exp` + 20,5B de tabela n-gram Engram no shard 2 + MTP embutido; unsloth UD-Q4_K_XL). **`-ncmoe 38`** — SEMÂNTICA POR CAMADA (fonte arg.cpp: move as experts das PRIMEIRAS N camadas p/ CPU; 2 últimas camadas com experts na GPU), **`-ot per_layer_token_embd=CPU`** OBRIGATÓRIO (Engram), `-ub 512`, draft-mtp n-max 2. **Medido 2026-12-04 (A/B engine stock vanilla): decode 42,6-43,6 t/s curto / 40,5 @9k, prefill 762 t/s @9k, VRAM processo 6598 MiB @131k** (+10% de decode vs ncmoe 999, que media 5000 MiB). **`--moe-cache-mib 1024` REJEITADO** (39,3 curto mas 33,4 @9k = thrash -15%; 1 GiB = 5% do pool de ~19 GB, abaixo do joelho 20-30%). pdcache e2e validado (unload → prompt_n 4 de 1417). Requer engine ≥ 59b716523 (PR #33626) — stock oficial 12949/ee4671584 (02/12, pré-Qwen4) NÃO abre. Com JOGO aberto: subir p/ ncmoe 39 (+5%, 6036 MiB) ou 999. Shard 2 em HARDLINK com a IQ3_XXS (ver config). mmproj-F16 em disco, visão ainda não exposta. Sem draft: 37,7 t/s; draft n-max 4: 24,6 t/s (pior). **Strata 0.1.73 RECUSAVA** (tokenizador sem a regra 'qwen4'; issue #7773) — **RESOLVIDO no 0.2.28**: a entry rápida agora é a `Strata_Qwen4_35B_A3B` (abaixo); esta permanece como o caminho p/ pdcache, visão futura (mmproj-F16) e LoRA |
| `Qwen4_35B_A3B_ISTA_IQ3_XXS` | pdcache | 131072 | 5988 MiB | GSQ-RCO **IQ3_XXS** do ISTA-DASLab (quant **NÃO-UNIFORME**: tipo por tensor, 3,25 bpw — experts em IQ1_M/IQ2_XXS/IQ2_XS/IQ2_S/IQ3_XXS/IQ3_S, atenção/output IQ4_XS..Q6_K), ao lado do Q4 **só p/ comparação (2026-12-06)**. Shard 1 15,54 GB (vs 24,72); shard 2 = a tabela Engram IQ4_NL do Q4 em **HARDLINK**. **Medido 2026-12-06 (mesmo harness, temp 0): `-ncmoe 38 -ub 1024` = prefill 1047 @2k / 1493 @11k t/s, decode 56,2/60,1, processo 5988 MiB; `-ub 512` = 804/1067 e 58,2/57,7 @5436 MiB; ncmoe 999 = 50-52 @4896 MiB.** vs `Qwen4_35B_A3B` (UD-Q4_K_XL) no llama.cpp (642/851, 48,4/45,2, 6540 MiB): **+20-33% decode, +25-75% prefill, −1,1 GiB**, qualidade equivalente (7/7 testes iguais, incl. AIME-style; cartão do ISTA: 99,6% da task avg do BF16). **NÃO roda no Strata** — re-testado 2026-12-06 na última versão (imagem 0.2.28, Control 0.1.75.2, engine q4_lite 0.1.75.1; `strata update --check` = mais novo do feed): o prep monta trunk/pack e o engine recusa no load em `layer 1's experts are ?/IQ2_XXS (ggml types 29/16) ... no GPU kernels for` (29 = **IQ1_M**, 16 = IQ2_XXS; a camada 1 do ISTA é gu IQ1_M + down IQ2_XXS). O `main` do Strata já tem IQ1_M no `iq_kernels.hpp` — deve funcionar num release futuro. A `Strata_Qwen4_35B_A3B` segue o caminho rápido |
| `Strata_Qwen4_35B_A3B` | **Strata** (docker) | 131072 | ~6,5 GiB | Qwen4-35B-A3B na engine **q4_lite** (imagem 0.2.28, engine 0.1.75.1 EMBUTIDA em `shapes/q4_lite` — sem download no start), MESMO GGUF da entry llama.cpp via `--model-path`. **O CAMINHO RÁPIDO do Qwen4**: decode **55,7-58,5 t/s** (+30-37% vs llama.cpp), prefill **1574-1794 t/s** de 5,5k→127k **sem degradação** (llama.cpp degrada), decode com ctx cheio 59,4 @64k / 53,9 @127k, needle ✓ @55k (e2e 32,7 s). MTP auto (o engine escolhe `--spec 2`; head embutida, zero download). 1º start após limpeza: preparação one-time de trunk40.gguf 24 GB + pack (~28 GB em Strata-data). `--vision off`: o mmproj-BF16 publicado difere 384 bytes do F16 local e o Strata exige tamanho exato |

**Removidos em 2026-12-01 — troca para a RTX 3060 Ti 8 GB (entries fora do
`config.yaml`; **GGUFs APAGADOS no mesmo dia — ~39 GB liberados**, receitas no
git history e download em `MODELS_INSTALL.md`):**

- `Gemma4_12B` (Gemma 4 12B IT QAT, multimodal visão+áudio) — densa de 48
  camadas: **6390 MiB só de pesos na GPU** (medido) + KV 576 MiB @131k;
  para caber no envelope seriam ~18 das 48 camadas na CPU (decode ~12-15
  t/s vs 40). Era o melhor denso do zoo; sem substituto denso no nicho.
- `Ornith1.5_9B` (densa, MTP self-draft) — **4956 MiB de pesos** + KV 1152
  MiB + RS 150 MiB (híbrido GDN): precisa ~14 das 34 camadas na CPU (decode
  ~20 vs 58 t/s).
- `MiMo2.6_9B` (densa 9B, visão) — **5014 MiB de pesos** + KV 1152 MiB +
  mmproj f16 ~880 MiB ≈ 7,8 GiB só de buffers; ~18 camadas na CPU p/ fechar.
- `bonsai-27b-ada`, `bonsai-27b-ada-uncensored`, `bonsai-27b-ada-8g-2u`
  (família ada, forçada no KV tiered) — **5826 MiB de pesos** + RS 748 MiB
  (draft MTP) + KV tiered 2304 MiB (linha `--kv-vram-cells 24576`) > 8,8
  GiB; mesmo com KV todo em RAM e MTP off o processo começa em ~6,1 GiB.
  A `-8g-2u` já era a receita de 8 GB **headless** (7716 MiB) — não cabe
  com o desktop ocupando 1,1 GiB.
- `bonsai-2.5-27b`, `bonsai-2.5-27b-uncensored` — **5668 MiB de pesos** +
  KV 2304 MiB @131k (19,1 KiB/token) + compute = 8,1 GiB de buffers; os
  pesos sozinhos consomem 92% do orçamento. Caberia só com ~16 das 66
  camadas na CPU + ctx ≤ 32k.
- `LFM2.5_24B_A2B_IQ2_M` (100% GPU na 3060 12 GB, decode ~106 t/s) — o
  GGUF pede 7178 MiB de buffer CUDA0: cudaMalloc falha no load. Com offload
  de experts vira a própria `LFM2.5_24B_A2B` (Q4_K_M, quant melhor).

**Nota de leitura**: os blocos históricos abaixo (migração de 2026-11-23,
limpezas de disco, remoções anteriores) seguem válidos como registro — só os
números de VRAM/throughput dizem respeito à 3060 12 GB.


> **Migração de 2026-11-23 — uncensored via LoRA AtomicChat (~123 GB
> liberados):** o dir `models/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF/`
> (~96 GB únicos — o shard 2 era hardlink dos originais) foi APAGADO e as
> entries `Strata_Abl_Q2_0`/`Strata_Abl_IQ3_S` re-montadas como
> `Strata_Q2_0`/`Strata_IQ3_XXS` servindo os GGUFs ISTA ORIGINAIS (mesma
> engine, mesmas medições — o pack do ISTA vale; o mismatch
> ArenaExpertSource era só com o abliterated). A UNCENSORED migrou para o
> llama.cpp: mesmos GGUFs ISTA + LoRA AtomicChat 318 MB — NADA duplicado em
> disco; a IQ3_S saiu do zoo (base e uncensored) e deu lugar à IQ3_XXS
> (shard 1 54,8→47,0 GB). Custo: a uncensored no llama.cpp perde ~45% de
> decode para o LoRA (14 t/s vs 26 base; vs 55 do Strata abl antigamente).
> Receitas antigas no git history.
>
> **Limpeza de disco 2026-11-24 (~203 GB liberados no NVMe):** (a) APAGADO o órfão
> `~/.local/share/strata/Strata-data/models/Q2_0/` (62 GB — cópia pré-migração
> de 18/11; as entries Strata leem os GGUFs ISTA do oraculo via `--model-path`,
> a cópia local ficou órfã; mmproj/mtp/packs/dflash2 do Strata-data EM USO,
> mantidos); (b) APAGADO o órfão `models/Qwen3.6-35B-A3B-MTP-GGUF/` (22 GB —
> sobreviveu à remoção da entry em 2026-11-12; re-instalável via
> `MODELS_INSTALL.md`); (c) `models/comfyui/` (119 GB) MOVIDO p/
> `models/comfyui/` (119 GB) MOVIDO p/ `/run/media/jocic/XRAYLAB/comfyui`
> (SSD XRAYLAB /dev/sdb) com symlink `models/comfyui → /run/media/jocic/XRAYLAB/comfyui`
> (docker resolve no start do container — nada muda no compose; fstab fixado
> 2026-12-01 — era automount do udisks; detalhes no DOCKER.md).
>
> **Removidos em 2026-11-21 — a pedido do owner (entries; GGUFs mantidos
> ATÉ 2026-11-23, quando a migração para o LoRA os apagou — ver acima):**
> `Qwen3.8_Flash_Next_Abl_Q2_0` e `Qwen3.8_Flash_Next_Abl_IQ3_S`
> (llama.cpp stock) — redundantes com as entries Strata, que rodavam o
> MESMO GGUF abliterated ~2,4× mais rápido (55 vs 24 t/s; 35 vs 18 t/s).
> Receita preservada no git history do config.yaml.
>
> **Removidos em 2026-11-12 — consolidação em torno do Qwen3.8-Flash-Next
> (4 modelos, ~98 GB de GGUFs apagados):** `Qwen3.6_35B_A3B` (MTP; 21,9 GB —
> a variante uncensored segue na entry Hauhau_Aggressive),
> `Ornith1.5_35B_MTP` (17,0 GB), `MiniCPM-V_4.7_35B` + `_Uncensored` (20,8 GB
> c/ mmproj + LoRA) e `Flint_40B_A2.5B` (21,8 GB). Todos re-instaláveis via
> `MODELS_INSTALL.md`.

> **Removidos em 2026-10-30 — poda do zoo a pedido do owner (10 entries,
> ~156 GB de GGUFs apagados):**
> `SageA1.5_35B`, `Apodex1.1_35B`, `NexN2.5_35B`, `BigBangv1_35B` (o batch
> qwen3_5_moe inteiro — redundantes com Qwen3.6/MiMo/Ornith; ~91 GB),
> `Nemotron3.5_Bolt_74B` (decode mínimo do zoo ~19 t/s; pesos + mmproj +
> draft DFlash LiLiCorr ~24,8 GB),
> `Flint_40B_A2.5B_Uncensored` (Heretic; entry base Flint removida em
> 2026-11-12; ~24,2 GB),
> `Qwen3.5_9B_HauhauCS` (~6,5 GB), `LFM3_1.7B` (inclui a alternativa
> QAD-Q4_0; ~2,1 GB), `MiniCPM-V_4.7_1B` (~1,8 GB) e `bonsai-27b`
> (trunk PTQ1_0 ~5,9 GB; o mmproj Q8_0 permanece — compartilhado com as
> entries ada; serving do 27B já migrado para a engine
> llama.cpp-bonsai-ada). Todos re-instaláveis via `MODELS_INSTALL.md`.
> A engine PrismML segue em uso pelos bonsai-9b.

> **Removidos em 2026-10-28 — `Xing4.0_29B_A4B` + engine `llama.cpp-xing`**
> (GGUF ~17 GB apagado, imagem Docker removida): desclassificado pelo
> colapso de prefill em profundidade no fork (bateria 2026-10-27: 227 t/s
> @32k, 65 @130k vs ~1000 dos irmãos qwen3_5_moe — caminho de atenção do
> fork; investigação não vale o esforço). Entry, macro `docker-xing`,
> `engines/llama.cpp-xing/` e imagem removidos; reativável via git history
> se o fork (PR ggml-org#29012) corrigir o caminho de atenção.
> **Strata REATIVADO EM OUTRA FORMA em 2026-11-12**: o Qwen3.8-Flash-Next
> voltou ao zoo como `Qwen3.8_Flash_Next_IQ3_S` em GGUF padrão llama.cpp
> (arch `qwen4exp` no master; ISTA-DASLab GSQ-RCO) — a engine dedicada
> Niko1221/Strata e `engines/strata/` continuam removidos.
>
> **Removidos em 2026-10-26 — política do floor de contexto**: modelo que
> não atende o mínimo de 128k é removido do zoo (não mais sufixo `_XXk`).
> Precedente: **K2-Horizon 36B MoVA** (`K2Horizon_36B_MoVA_40k`, GGUF 21 GB
> apagado) — KV de 192 KiB/tok (48 camadas full-attention, 8 KV heads × 128)
> + os 64 experts MoVA fixos na GPU (o `-ncmoe` não os cobre, piso ~6,5 GB)
> limitavam o ctx validado a **40k**. Medido antes da remoção: decode
> ~16-18 tok/s, prefill ~814 tok/s, VRAM 10665 MiB @40k — tecnicamente
> funcional, desclassificado pela política. Arch `k2_horizon` suportada
> desde PR ggml-org#29535; re-instalável se a política mudar.
>
> **Removidos em 2026-10-13** (liberação de disco, GGUFs apagados + entries
> retiradas do config): LFM2.5-8B-A1B-Hermes (`LFM2.5_8B_A1B_Hermes`/`_128k`),
> Gemma4-12B-agentic-fable5 (`Gemma4_12B_Agentic`/`_128k`), Underdog-Saluki-27B
> (`Saluki27B_Qwen3.8_32k`), Qwen3.8-27B-GSQ-RCO-IQ2_XS
> (`Qwen3.8_27B_GSQ_IQ2_XS_32k`), Bonsai PQ2_0 (`bonsai-27b-pq2_0`; mantido
> só o PTQ1_0, o menor) e Gemma4-12B-QAT-Uncensored-HauhauCS-Balanced
> (`Gemma4_12B_Hauhau`/`_Hauhau_128k` + drafter MTP: `Gemma4_12B_MTP`/`_MTP_128k`
> — o draft morava no mesmo dir) e Mellum2.1-12B-A2.5B-Thinking
> (`Mellum2.1_12B_A2.5B`). ~49,5 GB liberados no total. **Strata**
> (`Strata`, Qwen3.8-Flash-Next Coder IQ1_M) removida em 2026-10-14: pesos
> 86G apagados do disco (worst prefill do zoológico, ~8 tok/s); **engine e
> infra de build REMOVIDAS em 2026-10-28** (imagem `strata:latest` +
> `engines/strata/` — nunca foi reativada; re-instalável do zero via git
> history se um dia o Qwen3.8-Flash-Next justificar). **Variantes de
> contexto `_96k`/`_128k`
> removidas em 2026-10-15** (sem apagar GGUFs): o floor subiu para 128k em
> todas as entries base com o KV quantizado q5_1/iq4_nl — as variantes
> ficaram redundantes (mesmos GGUFs, mesma receita). **Qwen3.8-27B-GSQ-RCO
> IQ2_XS-mtp** (`Qwen3.8_27B_GSQ_IQ2_XS_64k`) instalado e removido no mesmo
> dia (GGUF 8,2 GB apagado): não atende os requisitos mínimos — não alcança
> o floor 128k (denso híbrido GDN+SSM, KV/token alto: 96k nem carrega),
> prefill ~42 tok/s (ops GDN serializam CPU↔GPU), margem de VRAM ~550 MiB
> e decode dependente do draft-mtp (~7 tok/s sem ele).
> **Qwen3.8-35B-A3B-Distill** (`Qwen3.8_35B_Distill`) removida em 2026-10-16
> (GGUFs apagados, ~22 GB liberados): redundante com o zoológico Qwen3.6
> (mesma arch qwen35moe, aceitação MTP ~0,62 inferior) e uma das entries
> mais pesadas em VRAM/disco.

## Categorias de modelos (por MODELO, não por entry)

Um modelo pode pertencer a mais de uma categoria. Variantes do mesmo modelo
(GGUF/LoRA diferentes, ex.: base vs Heretic) herdam a categoria do modelo e
ganham a adicional quando aplicável.

- **SmallMoE** — MoE que PRECISA de offload de experts p/ RAM (`--load-mode
  none` + `-ncmoe`, regra 2); não cabem inteiras na VRAM:
  - LFM2.5-24B-A2B (64 experts top-4)
  - Qwen3.6-35B-A3B (entry base MTP REMOVIDA em 2026-11-12; resta a
    Uncensored Hauhau)
  - Qwen3.8-Flash-Next (512 experts top-10) — caso LIMITE da categoria:
    36-52 GB de experts no page cache via mmap, exigiu o upgrade de RAM p/ 64
    GB; exceção à regra 2. Duas formas de servir: engine **Strata** (`--model
    path` nos GGUFs ISTA, rápido: 56-69 t/s) para a BASE, e llama.cpp +
    LoRA (uncensored, 10-15 t/s) — na placa de 8 GB as duas exigem
    `-ncmoe 49`/ctx 128k; ver tabela
  - Inkling-2-Mini (128 experts top-8 looped; entries `Inkling2_Mini` +
    `_Uncensored`, 2026-11-21 — experts ~15,5 GB fixados na RAM, 1266 MiB de
    pesos na GPU; moe-cache **1024** desde 2026-12-01 — era 4096)
  - Qwen4-35B-A3B (256 experts top-8+1; entries `Qwen4_35B_A3B` llama.cpp +
    `Strata_Qwen4_35B_A3B` engine q4_lite — o caminho rápido, 2026-12-05; e a
    `Qwen4_35B_A3B_ISTA_IQ3_XXS` (GSQ-RCO não-uniforme do ISTA, llama.cpp, só
    p/ A/B — o Strata não tem kernel p/ os tipos mistos dos experts);
    todos com os experts ~19 GB na RAM; novo caso da família `qwen4exp`
    com tabela n-gram Engram de 20,5B params FORA da VRAM — projetada para
    SSD/RAM; no Strata a tabela PLE fica travada na RAM por política de
    residency do engine)
  - Sage-A1.5 35B, Apodex-1.1 mini, Nex-N2.5 mini, BigBang v1
    (arch qwen3_5_moe, batch 2026-10-26): REMOVIDOS em 2026-10-30 — ver
    "Removidos".
  - Nemotron-3.5-Bolt-74B-A9B (quant "24GB" ~sub-Q4, mas com offload;
    MoE 74B/9B, mmproj + draft DFlash LiLiCorr): REMOVIDO em 2026-10-30 —
    ver "Removidos".
  - Raon-1 mini 30B (KRAFTON): AVALIADO E BLOQUEADO 2026-10-26 — arch
    `raon1_mini` não existe no llama.cpp master nem em fork conhecido.
  - K2-Horizon 36B MoVA: REMOVIDO em 2026-10-26 — KV de 192 KiB/tok
    (48 camadas full-attention) + experts MoVA fixos na GPU limitavam o
    ctx a 40k, abaixo do floor de 128k (política de remoção, ver
    "Removidos").
- **Tiny** — densos que cabem 100% na VRAM em ~4-bit (Q4_K_M/QAT):
  - **A categoria ficou VAZIA na placa de 8 GB (2026-12-01)**: "cabe 100% na
    VRAM" num orçamento de ~6 GiB exclui qualquer denso ≥9B em Q4 (pesos
    5,0-6,4 GiB + KV + compute). Gemma4-12B, Ornith-1.5-9B e
    MiMo-V2.6-9B foram REMOVIDOS em 2026-12-01 — ver "Removidos" na seção
    de modelos. O nicho denso/edge hoje é coberto por:
    `bonsai-9b` (ternário 9B, 4,3 GiB), `LFM3_Omni_2B` (2B omni, 1,2 GiB)
    e pelas LoRAs uncensored do bonsai-9b.
  - MiniCPM-V 4.7 1B, Qwen3.5-9B (HauhauCS) e LFM3-1.7B: REMOVIDOS em
    2026-10-30 — ver "Removidos".
- **SuperCompressed** — quantização ABAIXO de Q4_K_M e ainda assim 100% VRAM
  (a categoria que **sobrou inteira** na placa de 8 GB):
  - LFM2.5-24B-A2B Q4_K_M via MoE-offload **não** entra aqui (é SmallMoE) —
    a variante unsloth IQ2_M que era 100% GPU foi REMOVIDA em 2026-12-01
    (pedia 7178 MiB de buffer CUDA0)
  - Bonsai 2 9B (PTQ1_0 ternário) — base e Uncensored (LoRA AtomicChat);
    **o único "100% VRAM" do zoo que cabe com folga** (4,3 GiB, 141 t/s)
  - Bonsai 2 27B e Bonsai 2.5 27B (PTQ1_0 ternário) — base e Uncensored:
    REMOVIDOS em 2026-12-01 (pesos 5668-5826 MiB + KV > orçamento); GGUFs
    apagados

Relevância para servir (uso agêntico/opencode) na 3060 Ti 8 GB: **alta** =
`Strata_Q2_0` (69 t/s de decode, Flash-Next base — o melhor custo/velocidade
do zoo), `Strata_Qwen4_35B_A3B` (56-58 t/s, prefill 1,6-1,8k t/s sem
degradação até 127k — o Qwen4 rápido, agêntico), `LFM2.5_24B_A2B` (47-53
t/s, agêntico), `Qwen3.6_35B_A3B` (44 t/s, multimodal uncensored),
`Qwen4_35B_A3B` (40 t/s, prefill 720 t/s @9k — o mesmo modelo no llama.cpp,
caminho p/ pdcache/visão/LoRA), `bonsai-9b` (141 t/s, denso ternário) e
`Qwen3.8_Flash_Next_IQ2_0_Uncensored` (14 t/s, uncensored do Flash-Next —
lento, mas único caminho uncensored com janela 128k); **média** =
`Strata_IQ3_XXS` (56 t/s, mais apertado em VRAM), `Inkling2_Mini` (12 t/s,
visão + reasoning pesado) e `LFM2.5_24B_A2B_2G`/`LFM3_Omni_2B` (edge);
**baixa** = `Inkling2_Mini_Uncensored` e `Qwen3.8_Flash_Next_IQ3_XXS_Uncensored`
(10-13 t/s, prefill < 250 t/s — o preço de ser uncensored nesta placa).

---

## docker-compose (llama-swap + serviços auxiliares)

`llama-swap` (container do proxy — ver "Arquitetura"; `network_mode: host`,
Docker socket, repo montado no mesmo caminho; `restart: unless-stopped`, então
sobe no boot) · `open-webui` (host `:8080`, conecta ao proxy via `OAI_API_BASE`,
`WEBUI_SECRET_KEY` obrigatório p/ persistir tokens OAuth/MCP) ·
`open-terminal` (execução agêntica `:8000`, requer modelo com Function
Calling = Native) · `searxng` (`:8888`, JSON habilitado) · `openwa` +
`openwa-docker-proxy` (WhatsApp/MCP `:2785/mcp`, key em
`data/openwa/.api-key`; proxy restrito `tecnativa/docker-socket-proxy` — com
o llama-swap, são os DOIS containers que falam com o Docker socket, por
motivos distintos: escopo restrito do openwa x orquestração de containers
de modelo) · `mcp-playwright` (`:8931/mcp`, `mcr.microsoft.com/playwright/mcp`
pinado, headless) · `mcp-memory` (`:8932/mcp`, supergateway faz a ponte
stdio→Streamable HTTP do `@modelcontextprotocol/server-memory`; grafo em
`mcp-data/memory.json`, **compartilhado com o memory do opencode** —
`MEMORY_FILE_PATH` aponta para esse caminho) · `comfyui` (`:8188`,
yanwk/comfyui-boot pinado; Qwen-Image 2.1 Turbo int8, geração + edição) ·
`mcp-comfyui` (`:8933/mcp`, **MCP oficial da Comfy-Org** — `comfy-mcp` +
`comfy-cli` pinados, build local em `mcp/comfy-mcp/`; stdio→HTTP via
supergateway, mesma porta/URL do antigo joenorton p/ não tocar no
`webui.db`, rollback em `mcp/comfyui-mcp-server/`; fluxo do agente:
`list_workflow_slots` → `set_workflow_slot` → `run_workflow` →
`fetch_outputs` sobre os templates `*.ui.json` copiados p/
`data/comfy-mcp/workflows/` — os `*.json` API-format com `PARAM_*` são só
referência; hit no gpu-shim `:8188` via `COMFY_LOCAL_URL`, regra 8 intacta).
Detalhes: `DOCKER.md`.

> **Estado no repo (2026-10-14)**: os serviços do compose não usam mais
> volumes nomeados do Docker — tudo em binds `./data/<serviço>/`
> (gitignored): `data/open-webui/` (webui.db, uploads, RAG),
> `data/open-terminal/`, `data/openwa/` (+ `.api-key` e sessions),
> `data/9router/`, `data/comfyui/` (caches hf/torch), `data/searxng/`
> (`settings.yml` com secret). O `webui.db` fica assim visível/backupável;
> lembrar que o banco tem precedência sobre o env (regra 6).

> Design: stack request-driven e **deliberadamente não-autônomo** — sem
> agentes/workflows em background que possam requerer VRAM sem supervisão
> (GPU compartilhada). `-np 1` em todas as entries (single-user).

---

## Troubleshooting rápido

- **Modelo não carrega**: GGUF existe em `models/<dir>/`? →
  `docker logs --tail 50 llama-swap` → `docker logs ls-<Modelo>` (enquanto Up).
- **Falha de carga / `exit 125`**: primeiro `nvidia-smi` (jogo/desktop
  ocupando VRAM → OOM de compute buffer); senão, retry ou restart (flake
  conhecido). Container de modelo órfão (`ls-*`) é limpo pelo
  `llama-swap/entrypoint.sh` no start do proxy; manual: `docker rm -f ls-<Modelo>`.
- **Modelo some/no responde, log do llama-swap com `read error during body
  copy` + `upstream process exited unexpectedly`**: processo morto por RAM —
  snapshot do prompt cache maior que a memória disponível (ver regra 9,
  correção de 2026-10-18 com guarda de MemAvailable). Confirmar com
  `docker events` (attr `oomKilled=true`) e `free -g`; mitigar com
  `--cache-ram` menor ou conversas mais curtas.
- **Decode absurdamente lento em MoE**: falta `--load-mode none` (regra 2).
- **Swap "lento" entre modelos**: o container NÃO é o gargalo — medido
  2026-10-11 (GPU idle): Docker kill→create→start ~0,7 s; `docker run` →
  health com GGUF na page cache 2,4 s; swap Gemma↔LFM com cache quente 3,7 s;
  com GGUF frio 10–30 s. O custo real é recarregar pesos com a page cache
  fria: 31 GiB de RAM não seguram o cache quando Qwen3.6 (22 GB,
  `--load-mode none`) e Strata (~30 GB travados) rodam — depois deles todo
  swap vira leitura fria do NVMe. O llama-swap v263 NÃO reusa container
  entre entries (o multi-model nativo do llama-server `/models/load` foi
  removido do binário; `groups`/`matrix` só orquestram processos
  concorrentes). Alavanca disponível se um dia valer a pena:
  `filters.setParamsByID` funde variants que diferem só em sampling num
  único entry (mesmo processo, zero swap) — não aplicada.
  **UPGRADE 2026-11-12: v263 → v272** (`llama-swap/install.sh` baixa o
  latest). Motivo: o capcompat do v263 quebrava com os Qwen3.8-Flash-Next —
  o /props do llama.cpp reporta `chat_template_caps.reasoning_effort_levels`
  como ARRAY e o v263 esperava bool; a falha de discovery desregistrava o
  modelo do router e TODA request posterior dava 404 "no router for
  requested model" (as 1-2 primeiras passavam pelo fast-path antes do
  probe). O v272 ainda loga a falha no 1º probe mas re-probeia com sucesso
  e o router se mantém — sleep/wake e swaps validados.
- **YAML inválido**: o container `llama-swap` entra em crash-loop no start —
  o erro aparece em `docker logs --tail 30 llama-swap` (ex.: chave duplicada
  no entry). Corrigido o config, `./manage.sh swap restart`.
- **Storage**: `du -sh models/*/` — repo agora no **NVMe** (`/home/jocic/oraculo`,
  migrado do SATA 220 GB em 2026-10-14); GGUFs órfãos (sem entry no
  config) são candidatos a remoção.
