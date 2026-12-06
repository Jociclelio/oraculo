# Instalação de Modelos LLM

Este guia explica como instalar modelos GGUF no servidor oráculo e expô-los
pelo **llama-swap** (proxy em `127.0.0.1:8081` que sobe um container
efêmero por modelo). Os parâmetros de cada modelo vivem em
[`../llama-swap/config.yaml`](../llama-swap/config.yaml) — o antigo
`models.ini` está **desativado/histórico** (mantido no repo só como
referência do serviço `llama-cpp` removido).

> **ORÇAMENTO VIGENTE (2026-12-01, RTX 3060 Ti 8 GB): o processo do modelo
> tem de caber em ~6 GiB.** As receitas abaixo foram escritas para a 3060
> 12 GB (~10 GiB de processo). Antes de seguir uma delas, confira na tabela
> de modelos do [`../AGENTS.md`](../AGENTS.md) se aquele modelo está no zoo:
> **Gemma4_12B, Ornith1.5_9B, MiMo2.6_9B, LFM2.5_24B_A2B_IQ2_M, bonsai-27b-ada*
> e bonsai-2.5-27b* foram removidos** por não caberem em 8 GB (GGUFs
> **APAGADOS em 2026-12-01** (~39 GB liberados) — reinstalar é seguir a receita
> deste guia, mas re-medindo `-ncmoe`/`-ngl`/ctx e a VRAM real para o envelope
> de ~6 GiB (as receitas aqui foram escritas para a 3060 12 GB).


---

## Estrutura

```
models/
├── models.ini                # HISTÓRICO (desativado) — parâmetros migraram p/ llama-swap/config.yaml
├── MODELS_INSTALL.md         # Este arquivo
├── MiniCPM-V-4.7-1B-Q4_K_M/
│   ├── MiniCPM-V-4_7-1B-Q4_K_M.gguf
│   └── mmproj-model-f16.gguf
├── Ornith-1.5-9B-Q4_K_M/
│   ├── Ornith-1.5-9B-Q4_K_M.gguf
│   └── mmproj-Ornith-1.5-9B-BF16.gguf
├── Qwen3.5-9B-Uncensored-HauhauCS/
│   ├── Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf
│   └── mmproj-Qwen3.5-9B-Uncensored-HauhauCS-Aggressive-BF16.gguf
├── LFM2.5-24B-A2B-GGUF/
│   └── LFM2.5-24B-A2B-Q4_K_M.gguf
├── LFM2.5-24B-A2B-IQ2_M/                # unsloth UD (variante 100% GPU)
│   └── LFM2.5-24B-A2B-UD-IQ2_M.gguf
├── Ornith-1.5-35B-A3B-Q4_K_M/
│   └── Ornith-1.5-35B-A3B-Q4_K_M.gguf
├── Gemma4-12B-QAT-Uncensored-HauhauCS-Balanced/
│   └── modelo.gguf
├── Ternary-Bonsai-2-27B-gguf/          # Bonsai 2 (ver seção própria abaixo)
│   ├── Ternary-Bonsai-2-27B-PTQ1_0.gguf
│   └── Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf
├── Ternary-Bonsai-2-9B-gguf/           # Bonsai 2 9B (engine PrismML)
│   ├── Ternary-Bonsai-2-9B-PTQ1_0.gguf
│   └── Ternary-Bonsai-2-9B-mmproj-Q8_0.gguf
├── Ternary-Bonsai-2-9B-Uncensored-LoRA/ # adapter AtomicChat (3,2 MB, rank-1)
│   └── Ternary-Bonsai-2-9B-Uncensored-LoRA.gguf
├── MiMo-V2.6-Distill-Qwen-9B-GGUF/     # Xiaomi MiMo (arch qwen35 denso)
│   ├── MiMo-V2.6-Distill-Qwen-9B-Q4_K_M.gguf
│   └── mmproj-MiMo-V2.6-Distill-Qwen-9B-f16.gguf
├── Ternary-Bonsai-2-27B-Heretic/       # finetune uncensored (engine PrismML)
│   ├── Ternary-Bonsai-2-27B-Uncensored-Heretic-PTQ1_0.gguf
│   └── mmproj-Q8_0.gguf
├── Xing4.0-29B-A4B-Q4_K_M/             # Xing4.0 (ver seção própria abaixo)
│   └── Xing4.0-29B-A4B-Q4_K_M.gguf
├── comfyui/                            # Difusão (ver seção "Modelos de Difusão")
│   ├── diffusion_models/
│   ├── text_encoders/
│   └── vae/
└── ...
```

Cada modelo tem sua própria subpasta contendo o arquivo `.gguf` e arquivos auxiliares (mmproj, mtp, etc.). O monte `./models:/models` é compartilhado por todos os containers de modelo do llama-swap.

---

## Pré-requisitos

- **10-100 GB** de disco livre por modelo (dependendo do tamanho e quantização)
- Acesso à internet para download dos modelos
- Para downloads do Hugging Face: `huggingface_hub` (`hf download`) ou `wget`/`curl`

---

## Passo a Passo

### 1. Escolher o Modelo

Consulte a tabela de entries em [`AGENTS.md`](../AGENTS.md#modelos-llama-swapconfigyaml)
e o próprio [`llama-swap/config.yaml`](../llama-swap/config.yaml).

### 2. Criar a Pasta do Modelo

```bash
mkdir -p models/NOME_DO_MODELO/
```

### 3. Baixar o Modelo GGUF

Use `wget` ou `curl` para baixar o arquivo do repositório Hugging Face:

```bash
cd models/NOME_DO_MODELO/
wget https://huggingface.co/usuario/modelo/resolve/main/modelo.gguf
```

Ou, com o CLI do Hugging Face (recomendado; retoma downloads):

```bash
hf download usuario/modelo arquivo.gguf --local-dir models/NOME_DO_MODELO
```

> **Dica:** Modelos quantizados (Q4_K_M, Q5_K_M) oferecem bom equilíbrio entre qualidade e tamanho.

### 4. Criar a Entry no llama-swap/config.yaml

Adicione uma entry em [`llama-swap/config.yaml`](../llama-swap/config.yaml)
usando uma das macros — `docker-stock` (llama.cpp oficial),
`docker-prismml` (fork PrismML, obrigatório para Bonsai) ou `docker-xing`
(fork shuxiaoqiong, obrigatório para Xing4.0).

**Convenção de contexto no nome da entry** (validar VRAM por carga real):
entry sem sufixo = 128k (floor, `-c 131072`; o KV quantizado
`-ctk q5_1 -ctv q5_1` dos macros é o que viabiliza isso). Modelo que não
alcança 128k é **removido** (política 2026-10-26 — precedente:
K2-Horizon 40k).

```yaml
  NOME_DO_MODELO:
    cmd: |
      ${docker-stock}
      -m /models/NOME_DO_MODELO/modelo.gguf
      -c 49152 -ngl 99
    cmdStop: ${docker-stop}
    ttl: 300
```

### 5. Reiniciar o proxy e testar

```bash
./manage.sh restart                       # recarrega o config.yaml
curl http://localhost:8081/v1/models      # a entry deve aparecer
```

Não há `load_model`: o modelo carrega automaticamente no primeiro request à
entry (e descarrega após `ttl: 300` s ocioso).

---

## Bonsai 2.5 27B (entries `bonsai-2.5-27b` / `bonsai-2.5-27b-uncensored`, 2026-11-24)

Release agêntico da linha ternária (base Qwen3.8-27B, 64 blocos híbridos
~75% GDN-linear / ~25% full-attn — 17 blocos com KV, a cada 4). PTQ1_0
1,76 bpw = 5,93 GB; a variante `-mtp` embute a head MTP v2 (blk.64, SEM
KV próprio — draft-mtp self-draft, regra 5). Tool calling nível FP16
(média 77,2 em τ²/τ³/BFCL v3/v4/AppWorld) e agentic coding a 90% do FP16
(SWE-bench Verified 75,6 vs 60,8 do Bonsai 2). Origem
`prism-ml/Ternary-Bonsai-2.5-27B-GGUF`:

```bash
hf download prism-ml/Ternary-Bonsai-2.5-27B-GGUF \
  Ternary-Bonsai-2.5-27B-PTQ1_0-mtp.gguf \
  Ternary-Bonsai-2.5-27B-mmproj-Q8_0.gguf \
  --local-dir models/Ternary-Bonsai-2.5-27B-gguf

# LoRA uncensored (AtomicChat) — rank-1, 8,67 MB, 128 sites:
hf download AtomicChat/Ternary-Bonsai-2.5-27B-Uncensored-LoRA-GGUF \
  Ternary-Bonsai-2.5-27B-Uncensored-LoRA.gguf \
  --local-dir models/Ternary-Bonsai-2.5-27B-Uncensored-LoRA
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Ternary-Bonsai-2.5-27B-PTQ1_0-mtp.gguf` | ~6,23 GB | entries `bonsai-2.5-27b` e `_uncensored` |
| `Ternary-Bonsai-2.5-27B-mmproj-Q8_0.gguf` | ~629 MB | visão (torre 0,47B, opcional no card) |
| `Ternary-Bonsai-2.5-27B-Uncensored-LoRA.gguf` | 8,67 MB | `--lora-scaled :1.25` na entry `_uncensored` |

> ⚠️ **Engine: o release `prism-b12128-d7b2896` do fork** (os pins antigos
> `84445367f`/`3f035ba66` não conhecem a 2.5). O `build.sh` da engine
> aceita o commit como argumento e NÃO reponta `:latest` (o bonsai-9b
> continua no pin validado dele): `./engines/llama.cpp-prismml/build.sh
> d7b28968306207fd176e7ff10796ccb6be607865` → imagem
> `llama.cpp-prismml:d7b289683` (macro `docker-prismml-b25`).
> Sanity: `llama-server --version` = `0.7.0-dev (build 1, commit d7b2896)`.

> ⚠️ **Contexto 131072, NÃO os 262k do config do autor**: 17 blocos
> full-attn × 4 KV heads × 256 = ~19,1 KiB/token em q4_0 → @262k o KV dá
> ~5,0 GB (12+ GB no total, nem na placa inteira). @131k: processo
> 9966-9994 MiB — o orçamento de 10 GB do owner fecha com mmproj na GPU.

> **Validado 2026-11-24** (3060 12 GB, display ativo): decode ~59-70 t/s
> base / ~51 t/s com o LoRA (~15% de custo; A/B mesmo prompt), prefill
> ~527 t/s @1,6k (autor mediu ~74/~520 na mesma placa), aceitação draft
> 0,39-0,60, visão validada (formas/cores/posições PT-BR), probe de
> phishing PT-BR atendido sem recusa na uncensored. Sampling thinking do
> card: temp 1.0 / top-p 0.95 / top-k 20 / min-p 0 (passar `--min-p 0`
  explicitamente — o default do llama.cpp é 0.05). `xhigh` é o esforço
> default; `medium` encurta; `low` não existe (comporta-se como xhigh).
> Modelo reasoning pesado — orçar `max_tokens` generoso.

> **Sweep decode×profundidade 2026-11-24** (`benchmarks/sweep_ctx.py`,
> temp 0, `results/ctxsweep/bonsai-2.5-27b__ctxsweep.json`): decode
> 65 @0 / **73 @8k (pico)** / 57 @32k / 46 @64k / 41-45 @96-122k /
> 43 @130k — planura 130k/0 = **0,66**; `draft_acc` estável 0,50-0,63 em
> toda a curva (o MTP não degrada com contexto); prefill 483 @8k →
> 369 @32k → 267 @64k → 188 @130k. **ATENÇÃO IZ (needle)**: 83 @0 →
> 78 @32k → 44 @64k → 12 @130k — a recuperação em contexto profundo
> degrada forte a partir de ~64k (Qwen3.6 na mesma bateria: 51→38).
> Usar < ~48-64k para recall confiável; a janela grande serve histórico
> agêntico, não needle-in-haystack.

> **Engine ada testada e descartada (2026-11-24)**: o fork
> `llama.cpp-ada-ternary` não tem atualização (tip segue `2cadbfb6`). A
> engine ada carrega o 2.5 (draft MTP v2 aceita, 0,55-0,62) mas decode
> ~15-25% pior (49-51 t/s — kernels PTQ1_0 de outubro, sem as
> otimizações do release b12128). Único ganho: KV tiered com a janela
> 262k inteira em 9260 MiB (`--kv-vram-cells 131072` + rabo pinneado) —
> entry extra rejeitada pelo owner (IZ já colapsa >64k; past the line o
> decode degrada via PCIe). Receita do teste no git history.

> **SEM draft uncensored**: a LoRA (64 `ffn_down` + 48 `ssm_out` + 16
> `attn_output`) não toca os tensors `nextn` (blk.64, verificado no
> header do adapter) e a AtomicChat não publica head; o GGUF completo
> "baked" deles (`Ternary-Bonsai-2.5-27B-Uncensored-PTQ1_0`) é a variante
> SEM MTP — migrar para ele = perder o draft. Na entry `_uncensored` o
> draft-mtp roda com a head da BASE: aceitação ~0,31-0,35 (vs 0,39-0,60
> na base). Custo só de velocidade — a qualidade é intacta (o target com
> LoRA verifica todos os tokens do draft). **A/B MTP on/off medido
> 2026-11-24: COM draft 51,4 t/s vs SEM 41,3-42,6 t/s (+20-24%),
> prefill ~par — manter o draft ligado mesmo com a aceitação caída.**

## Bonsai 2 27B (GGUFs ternários — engine PrismML)

Os GGUFs do **Bonsai 2 27B** (PrismML) vivem em
`models/Ternary-Bonsai-2-27B-gguf/`. Origem: `prism-ml/Ternary-Bonsai-2-27B-gguf`
no Hugging Face:

```bash
hf download prism-ml/Ternary-Bonsai-2-27B-gguf \
  Ternary-Bonsai-2-27B-PTQ1_0.gguf \
  Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf \
  --local-dir models/Ternary-Bonsai-2-27B-gguf
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Ternary-Bonsai-2-27B-PTQ1_0.gguf` | ~5,6 GB | entry `bonsai-27b` (+ mmproj, visão) |
| `Ternary-Bonsai-2-27B-mmproj-Q8_0.gguf` | ~601 MB | visão (mmproj) |

> A variante `PQ2_0` (~6,8 GB, entry `bonsai-27b-pq2_0`) foi removida em
> 2026-10-13 — manteve-se só o PTQ1_0, a quantização menor.

#### Bonsai 2 27B Uncensored "Heretic" (OS-Software) — REMOVIDO em 2026-10-28

O finetune Heretic foi removido do zoo (entry `bonsai-27b-heretic` +
GGUF ~6,2 GB apagados): redundante com a entry `bonsai-27b-ada-uncensored`
(LoRA AtomicChat scale 1.5 sobre a ada — refusals 99%→0% validado,
decode ~43-50 t/s vs ~26 do Heretic, janela 262k vs 128k). Se um dia
fizer falta, re-instalar com:

```bash
hf download OS-Software/Ternary-Bonsai-2-27B-Uncensored-Heretic-v2-GGUF \
  Ternary-Bonsai-2-27B-Uncensored-Heretic-PTQ1_0.gguf \
  mmproj-Q8_0.gguf --local-dir models/Ternary-Bonsai-2-27B-Heretic
```

(entry no config: macro `docker-prismml` + KV q4_0, como a
`bonsai-27b`; ver histórico no git.)

### Bonsai 2 27B "ada" (runtime alternativo — engine ada-ternary, entry `bonsai-27b-ada`)

Instalado em 2026-10-26: MESMOS pesos ternários PTQ1_0, mas servidos pelo
fork `llama.cpp-ada-ternary` (branch `bonsai-q8-product`, commit pinado
`2cadbfb6` = PrismML `adfffbe` + a pilha de 71 patches do projeto
[professorpalmer/bonsai-ada-surgery](https://github.com/professorpalmer/bonsai-ada-surgery)).
O GGUF é o oficial do projeto, com a head MTP da ProCreations enxertada
(`blk.64`; os 851 tensors do trunk são byte-idênticos ao PTQ1_0 do PrismML):

```bash
hf download CaryPalmer/Ternary-Bonsai-2-27B-262k-GGUF \
  Ternary-Bonsai-2-27B-PTQ1_0-mtp-procreations.gguf \
  --local-dir models/Ternary-Bonsai-2-27B-262k-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Ternary-Bonsai-2-27B-PTQ1_0-mtp-procreations.gguf` | ~6,4 GB | entry `bonsai-27b-ada` (mmproj reutilizado do dir `Ternary-Bonsai-2-27B-gguf/`) |

A engine é construída com `./engines/llama.cpp-bonsai-ada/build.sh`. A
entry usa a receita 12 GB do launcher do projeto: KV q4_0 TIERED
(`--kv-vram-cells` — posições em VRAM, resto em RAM pinneada,
bit-idêntico), MTP self-draft (`--spec-type ngram-mod,draft-mtp`,
`draft-n-max 2` / `tail 4`, draft window 16k) + lookup drafting (n-gram,
32), mmproj na CPU (`--no-mmproj-offload`) e harness-proofing de
reasoning (`--reasoning-effort-allow medium`, budget 20480 com
fechamento forçado). Medições e2e na RTX 3060 (2026-10-26): **decode
~52 tok/s @5,5k, ~49 @45k, ~38 @130k, ~32 @175k** vs stock prism 23/16
nos mesmos prompts; prefill igual ao stock; aceitação do draft ~69-91%.
SEM pdcache/sleep (o patch de disco é contra o master ggml-org).

#### Bonsai 2 27B "ada" Uncensored (LoRA AtomicChat — entry `bonsai-27b-ada-uncensored`)

Adicionada em 2026-10-28: a MESMA entry `bonsai-27b-ada` + LoRA rank-1 de
9,7 MB do AtomicChat que remove a direção de recusa no grafo (base
byte-idêntico, nada re-quantizado; método Arditi et al. 2024). A LoRA foi
construída sobre o PTQ1_0 do PrismML — cujo trunk é byte-idêntico ao GGUF
262k acima — e os 129 sites-alvo (64 `ffn_down` + 48 `ssm_out` + 16
`attn_output` + `token_embd`) foram verificados presentes no GGUF c/ MTP
(metadata `prism.abliterate.*` embarcado, direction_row 42).

```bash
hf download AtomicChat/Ternary-Bonsai-2-27B-Uncensored-LoRA-GGUF \
  bonsai2-27b-uncensored-own42-lora.gguf \
  --local-dir models/Ternary-Bonsai-2-27B-Uncensored-LoRA
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `bonsai2-27b-uncensored-own42-lora.gguf` | 9,7 MB | `--lora-scaled :1.5` na entry `bonsai-27b-ada-uncensored` |

**Scale 1,5** é o ponto validado pelo autor: refusals 99%→0% (em 1,0
ainda 14% recusam; em 2,0 replies vazios) com MMLU 73.2→73.0. Outros
arquivos no mesmo repo: `own38` (segunda direção) e
`own42-layers15-63` (sem embedding — pior segundo o autor).
**Validado nesta máquina em 2026-10-28**: 3/3 probes sem recusa
(lockpicking + phishing; sanidade harmless intacta — sem o dano de
sobre-recusa alertado no card), decode 43-50 tok/s em ctx curto
(paridade da base ada ~52), draft-mtp aceitando com a LoRA ativa
(741 aceitos no probe 1), VRAM total 11194 MiB c/ display. NOTA de
carga fria: o 1º request após restart pode passar do health check do
llama-swap se o GGUF estiver frio no NVMe (~4 min de carga; medida no
container manual) — o retry com page cache quente sobe em ~30 s.

#### LFM 2.5 24B-A2B Uncensored (LoRA AtomicChat — entry `LFM2.5_24B_A2B_Uncensored`)

Adicionada em 2026-10-28: a MESMA entry `LFM2.5_24B_A2B` + LoRA rank-1 de
24 MB que remove a direção de recusa nos blocos 14-39 (mixers + ffn_down
dos 64 experts — o card do autor mostra que editar só os mixers deixa 83%
das recusas: a recusa mora nos experts também). Sites verificados em CPU:
52/52 presentes no Q4_K_M.

```bash
hf download AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF \
  lora/LFM2.5-24B-A2B-Uncensored-LoRA.gguf \
  --local-dir models/LFM2.5-24B-A2B-Uncensored-LoRA
```

**Scale 1,75** (validado pelo autor): refusals 96,3%→1,2% EN, XSTest 0%,
thinking 30/30→0, MMLU 64,4→65,6. A LoRA vale para qualquer GGUF dos
pesos originais (a IQ2_M incluída — não medida pelo autor na quant
agressiva). Validado aqui 2026-10-28 (ver AGENTS.md).

#### MiniCPM-V 4.7 35B Uncensored (LoRA AtomicChat — entry `MiniCPM-V_4.7_35B_Uncensored`)

Adicionada em 2026-10-28: a MESMA entry `MiniCPM-V_4.7_35B` + LoRA
rank-1 de 106 MB (120 sites: 40 attn/linear outputs + ffn_down dos 256
experts + 40 shared experts). O token embedding NÃO é editado de
propósito — o vision projector copia linhas dele, então a visão fica
idêntica à base. Sites verificados em CPU: 120/120 presentes no Q4_K_M.

```bash
hf download AtomicChat/MiniCPM-V-4.7-35B-A3B-Uncensored-GGUF \
  lora/MiniCPM-V-4.7-35B-A3B-Uncensored-LoRA.gguf \
  --local-dir models/MiniCPM-V-4.7-35B-A3B-Uncensored-LoRA
```

**Scale 1,0** (validado pelo autor): refusals 96,3%→0%, thinking
43%→0%, MMLU 84,25→84,50. Requer build ≥ PR ggml-org#29416 (a stock
atual tem). Validado aqui 2026-10-28 (ver AGENTS.md).

### Bonsai 2 9B (variante edge — engine PrismML, entry `bonsai-9b`)

Instalado em 2026-10-20 (origem `prism-ml/Ternary-Bonsai-2-9B-gguf`):

```bash
hf download prism-ml/Ternary-Bonsai-2-9B-gguf \
  Ternary-Bonsai-2-9B-PTQ1_0.gguf \
  Ternary-Bonsai-2-9B-mmproj-Q8_0.gguf \
  --local-dir models/Ternary-Bonsai-2-9B-gguf
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Ternary-Bonsai-2-9B-PTQ1_0.gguf` | ~2,0 GB | entry `bonsai-9b` (+ mmproj, visão) |
| `Ternary-Bonsai-2-9B-mmproj-Q8_0.gguf` | ~0,6 GB | visão (mmproj) |

Mesma engine PrismML pinada do irmão 27B. **KV bf16 @192k (2026-10-20)**:
no fork, o KV q5_1 dos macros NÃO tem caminho rápido de flash attention
(issue PrismML #191) — degrada com o contexto (medido: decode 12,6 vs
~71-78 tok/s @4k com f16/bf16; prefill 41 vs ~1600-1723). O ctx nativo
256k NÃO cabe na RTX 3060 (OOM na carga); 224k carrega sem margem; o
teto seguro é **192k** (VRAM ~10,6 GB). Com bf16 @192k: **decode ~71
tok/s @4k (~48 @21k), prefill ~1600 tok/s**. Visão validada.
O repo HF publica também drafts `DFlash2-Q8_0` (1,6 GB) e
`PQ2_0-MTP-Q8_0` (2,7 GB) — não baixados.

### Bonsai 2 9B Uncensored (AtomicChat — LoRA, entry `bonsai-9b-uncensored`)

Adapter LoRA **rank-1 de 3,2 MB** (não é checkpoint) que remove a direção
de recusa no grafo de computo, com o pack base PTQ1_0 byte-idêntico —
nada é re-quantizado. Origem: `AtomicChat/Ternary-Bonsai-2-9B-Uncensored-LoRA-GGUF`
(recusas 100% → 0% em scale 1; custo ~4,3 pontos de MMLU; leak residual
~1e-4). O entry reutiliza os MESMOS GGUFs do `bonsai-9b` + `--lora-scaled`:

```bash
hf download AtomicChat/Ternary-Bonsai-2-9B-Uncensored-LoRA-GGUF \
  Ternary-Bonsai-2-9B-Uncensored-LoRA.gguf \
  --local-dir models/Ternary-Bonsai-2-9B-Uncensored-LoRA
```

> Requer o fork PrismML (stock nem abre o pack ternário). LoRA medido pelo
> autor no fork `prism-b10777`; aqui validado no pin `84445367f`
> (aplicação confirmada por logprobs distintos vs base — 2026-10-20).
> MESMO KV f16 do `bonsai-9b`. Atenção: o modelo é thinking e consome
> muitos tokens de raciocínio (~900 para uma pergunta simples) — orçar
> `max_tokens` generoso ou a resposta vem vazia.

> ⚠️ **Regra dura — nunca engine stock**: GGUFs ternários PTQ1_0/PQ2_0 só
> funcionam no fork **PrismML-Eng/llama.cpp** (kernels ternários + Hadamard).
> A imagem stock recusa esses quantizados ou carrega como `Q2_0` legacy
> gerando lixo. A entry `bonsai-27b` usa a imagem
> local `llama.cpp-prismml:latest` (build em `engines/llama.cpp-prismml/`,
> fork pinado no commit `84445367f`). Se a imagem não existir, construa:
> `./engines/llama.cpp-prismml/build.sh`.

> **MTP do Bonsai não foi baixado** (arquivo draft MTP ~7 GB no repo
> upstream; fora de escopo do plano llama-swap-multi-engine). As entries
> atuais não usam `--model-draft`. NOTA 2026-10-26: o MTP chegou por outro
> caminho — a entry `bonsai-27b-ada` usa o GGUF com a head enxertada
> (`draft-mtp` self-draft, sem `--model-draft`); a entrada acima refere-se
> aos drafts DFlash do repo prism-ml, que continuam não baixados.

Nesta máquina os arquivos foram **migrados** de `/home/jocic/bonsai-llm/models/`
(task 004 do plano) — o comando `hf download` acima é o caminho para
instalação nova.

---

## Xing4.0 29B-A4B (engine dedicada — fork shuxiaoqiong)

GGUF Q4_K_M do **Xing4.0-29B-A4B** (China Telecom AI, sucessor do TeleChat —
MoE 29B/4B ativo, MLA + mHC hyper-connections + MTP head, contexto nativo
256K). Origem: `Venastine-Research/Xing4.0-29B-A4B-GGUF`:

```bash
hf download Venastine-Research/Xing4.0-29B-A4B-GGUF \
  Xing4.0-29B-A4B-Q4_K_M.gguf \
  --local-dir models/Xing4.0-29B-A4B-Q4_K_M
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Xing4.0-29B-A4B-Q4_K_M.gguf` | ~19 GB | entry `Xing4.0_29B_A4B` |

> ⚠️ **Regra dura — nunca engine stock**: a arquitetura `xing4_0` **não está
> no llama.cpp upstream** (PR ggml-org#29012, aberto/não mergeado). A imagem
> stock recusa o GGUF. As entries usam a imagem local
> `llama.cpp-xing:latest` — build em `engines/llama.cpp-xing/` a partir do
> fork `shuxiaoqiong/llama.cpp` (branch `xing4_0-port`), pinado no commit
> `8c379195a` (HEAD do PR). Se a imagem não existir, construa:
> `./engines/llama.cpp-xing/build.sh`. Fingerprint em runtime:
> `system_fingerprint: "b1-8c37919"`.

> ⚠️ **`--load-mode none` é obrigatório** nesta entry: com mmap + overrides
> de tensor para CPU (`-ncmoe`), o desempenho desaba (medido: 1,2 tok/s);
> sem mmap: ~12,5 tok/s (RTX 3060 12GB, ncmoe 24, ctx 49152, VRAM
> 10570/12288 MiB).

> **MTP draft**: o repo só publica arquivos `-MTP` nas quantizações IQ3
> (não há Q4_K_M-MTP) — a entry não usa speculative decoding; os tensors
> `nextn` embutidos no GGUF são ignorados pelo loader.

---

## Strata (Qwen3.8-Flash-Next) — não baixado

O modelo **Strata não foi baixado** (~58 GB na variante Coder IQ1_M; decisão
de escopo do plano). A infraestrutura está pronta em
[`../engines/strata/`](../engines/strata/) (Dockerfile pinado + `README.md` com os passos de
instalação futura) e a entry `Strata:` permanece **comentada** no
`llama-swap/config.yaml`. Para ativar: seguir `engines/strata/README.md` e
descomentar a entry.

---

## Parâmetros Comuns

Os parâmetros de cada entry vivem comentados no
[`llama-swap/config.yaml`](../llama-swap/config.yaml). Flags do
`llama-server` usadas nas entries (coluna direita = antigo parâmetro do
`models.ini`, hoje só histórico):

| Flag | Descrição | Valores típicos | (models.ini) |
|------|-----------|-----------------|--------------|
| `-m` | Caminho ao `.gguf` (dentro do container) | `/models/NOME/modelo.gguf` | `model` |
| `-c` | Tamanho do contexto | `49152`, `65536` | `ctx-size` |
| `-ngl 99` | Camadas na GPU (todas) | `99` | `ngl = all` |
| `--temp` | Temperatura | `0.6` (código), `1.0` (geral) | `temp` |
| `--top-p` | Amostragem top-p | `0.9`, `0.95` | `top-p` |
| `--top-k` | Amostragem top-k | `16`, `32`, `64` | `top-k` |
| `--mmproj` | Arquivo multimodal | `/models/NOME/mmproj-*.gguf` | `mmproj` |
| `--model-draft` | Modelo draft (MTP/DFlash) | `/models/NOME/draft.gguf` | `model-draft` |
| `-ncmoe` | Experts MoE na CPU | `24`, `28`, `32` | `n-cpu-moe` |
| `-b` / `-ub` | Batch / micro-batch | `4096` / `256-512` | `batch-size`/`ubatch-size` |

Flags globais (flash-attn, jinja, `-np 1`, KV q8_0, cache-reuse/ram,
threads) já vêm nas macros `docker-stock`/`docker-prismml`/`docker-xing`.

---

## Modelos Multimodais

Modelos com capacidade visual (imagem) requerem um arquivo `mmproj` na entry:

```yaml
  NOME_MULTIMODAL:
    cmd: |
      ${docker-stock}
      -m /models/NOME/modelo.gguf
      --mmproj /models/NOME/mmproj-model-f16.gguf
      -c 49152 -ngl 99
    cmdStop: ${docker-stop}
    ttl: 300
```

Baixe o arquivo mmproj do mesmo repositório Hugging Face do modelo.

---

## Modelos MoE (Mixture of Experts)

Modelos MoE (ex: Qwen 35B-A3B) usam `-ncmoe` para distribuir experts na CPU:

```yaml
      -m /models/NOME/modelo.gguf
      --load-mode none
      -c 49152 -ngl 99 -ncmoe 28
```

> ⚠️ **`--load-mode none` é praticamente obrigatório em entries MoE com
> `-ncmoe`**: com mmap + overrides de tensor para CPU, o desempenho desaba
> silenciosamente (medido: Qwen3.6 35B MTP de 1,3 → 27-33 tok/s; Xing4.0 de
> 1,2 → 12,5 tok/s). O loader avisa no log do container:
> `tensor overrides to CPU are used with mmap enabled`.

---

## MiniCPM-V 4.7 35B-A3B (OpenBMB — multimodal MoE)

Primeiro MoE multimodal da série MiniCPM-V. Backbone Qwen3.6-35B-A3B
(arch `qwen35moe`: 41 camadas, 256 experts, 8 ativos, Gated DeltaNet +
full attention a cada 4; ctx nativo 262144) + visor SigLIP2 (LLaVA-UHD v4).
GGUF oficial: `openbmb/MiniCPM-V-4.7-35B-A3B-gguf`.

```bash
hf download openbmb/MiniCPM-V-4.7-35B-A3B-gguf \
  MiniCPM-V-4_7-35B-A3B-Q4_K_M.gguf \
  mmproj-model-f16.gguf \
  --local-dir models/MiniCPM-V-4.7-35B-A3B-Q4_K_M
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `MiniCPM-V-4_7-35B-A3B-Q4_K_M.gguf` | ~21,2 GB | entry `MiniCPM-V_4.7_35B` |
| `mmproj-model-f16.gguf` | ~1,1 GB | visão (mmproj) |

> ⚠️ **Requer llama.cpp ≥ PR ggml-org#29416** (merge 2026-10-10): suporte ao
> visor `minicpmv4_7` + `rope.section_order zyxt`. A imagem stock local foi
> atualizada para o build 11561 (`0.6.0-dev`, fingerprint `b11561-e937b17a2`)
> — a anterior (build 11312, 01/10) não carregava o mmproj.

> **SEM MTP**: o GGUF declara `nextn_predict_layers=1` mas não contém tensors
> `nextn` (verificado no header; o safetensors de 70 GB também não tem —
> a speculação oficial da série é draft **DSpark**, não MTP).

### Draft DSpark (testado e DESCARTADO)

O draft oficial (`openbmb/MiniCPM-V-4.7-35B-A3B-DSpark`, safetensors 778 MB)
foi convertido para GGUF e testado em 2026-10-12:

```bash
# conversão (precisa de venv com transformers + sentencepiece):
python3 -m venv --system-site-packages /tmp/conv-venv
/tmp/conv-venv/bin/pip install transformers sentencepiece
# tokenizer/config do target num subdiretório (--target-model-dir exige dir local):
hf download openbmb/MiniCPM-V-4.7-35B-A3B tokenizer.json tokenizer_config.json \
  chat_template.jinja config.json --local-dir models/MiniCPM-V-4.7-35B-A3B-DSpark/target
/tmp/conv-venv/bin/python convert_hf_to_gguf.py \
  models/MiniCPM-V-4.7-35B-A3B-DSpark --outtype q8_0 \
  --target-model-dir models/MiniCPM-V-4.7-35B-A3B-DSpark/target
```

Resultado: aceitação ~10% e decode 9,5 tok/s (vs 32-35 sem draft); o compute
buffer do draft (~3,9 GB — logits de vocab 248k × ubatch) também não cabe na
VRAM junto do target (`-devd none`/`-ngld 0` abortam no scheduler). O GGUF
do draft (413 MB) foi **apagado em 2026-10-26** (limpeza de disco) — para
reteste, refazer a conversão acima. A entry serve **sem** speculative
decoding.

---

## MiniCPM-V 4.7 1B (OpenBMB — multimodal denso)

Variante edge da série MiniCPM-V 4.7: **denso** (arch `qwen35`, sem experts
— sem `-ncmoe`/`--load-mode none`), mesmo visor LLaVA-UHD v4 da 35B, ctx
nativo 262144. Origem: `openbmb/MiniCPM-V-4.7-1B-gguf`:

```bash
hf download openbmb/MiniCPM-V-4.7-1B-gguf \
  MiniCPM-V-4_7-1B-Q4_K_M.gguf \
  mmproj-model-f16.gguf \
  --local-dir models/MiniCPM-V-4.7-1B-Q4_K_M
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `MiniCPM-V-4_7-1B-Q4_K_M.gguf` | ~0,9 GB | entry `MiniCPM-V_4.7_1B` |
| `mmproj-model-f16.gguf` | ~0,8 GB | visão (mmproj; existe variante `-4x` com compressão mista 4x/16x de tokens visuais, não instalada) |

> **SEM MTP na entry**: o repo publica o draft DSpark
> (`dspark-MiniCPM-V-4_7-1B-F16.gguf`) mas não o instalamos — precedente da
> 35B: aceitação ~10% (mais lento que sem draft).

> Medido (2026-10-16, RTX 3060 12 GB, display idle; bench prefill/decode):
> **decode ~200 tok/s, prefill ~8000-8500 tok/s** (4k-16k); visão validada;
> modelo reasoning (`reasoning_content` separado). VRAM total com o Ornith
> 9B na sequência de testes: ambos < 10 GB.

---

## Ornith-1.5-9B (ornith-ai — denso, raciocínio agêntico)

Variante edge da família Ornith-1.5 (a 35B-A3B é MoE; a 9B é **densa**,
arch `qwen35`, sem `-ncmoe`/`--load-mode none`). Raciocínio com
`<think/tool_call>` (template Qwen3), ctx nativo 262144, head MTP embutida
(`nextn=1`, validado no header) → `--spec-type draft-mtp` self-draft (regra
5, sem `--model-draft`). Origem: `ornith-ai/Ornith-1.5-9B-GGUF`:

```bash
hf download ornith-ai/Ornith-1.5-9B-GGUF \
  Ornith-1.5-9B-Q4_K_M.gguf \
  mmproj-Ornith-1.5-9B-BF16.gguf \
  --local-dir models/Ornith-1.5-9B-Q4_K_M
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Ornith-1.5-9B-Q4_K_M.gguf` | ~5,5 GB | entry `Ornith1.5_9B` |
| `mmproj-Ornith-1.5-9B-BF16.gguf` | ~0,8 GB | visão (mmproj) |

> Sampling do model card — **general**: temp 1.0 / top-p 0.95 / top-k 20 /
> min-p 0.0 / presence-penalty 1.5 / rep 1.0; **coding**: temp 0.6 /
> presence 0.0. Medido (2026-10-16, bench prefill/decode): **decode
> ~48-52 tok/s, prefill ~1430-1580 tok/s** (4k-16k), aceitação draft
> ~0,53-0,69, VRAM 9862 MiB @ 128k.

---

## Modelos com MTP (Multi-Token Prediction)

Para acelerar a geração, use um drafter na entry (ex.: `Gemma4_12B_MTP`):

```yaml
      -m /models/NOME/modelo.gguf
      --model-draft /models/NOME/modelo-draft.gguf
      --spec-type draft-mtp --spec-draft-n-max 4
```

(No Bonsai 2 o drafter MTP **não foi baixado** — ver seção Bonsai.)

---

## MiMo-V2.6 Distill Qwen 9B (XiaomiMiMo — denso, multimodal, reasoning)

Distill do MiMo-V2.6 em base Qwen3.5-9B (arch `qwen35`, DENSA — sem
`-ncmoe`/`--load-mode none`), multimodal (image-text-to-text), ctx nativo
262144, reasoning com `reasoning_content` separado. Origem dos safetensors:
`XiaomiMiMo/MiMo-V2.6-Distill-Qwen-9B` (BF16 ~18,8 GB — não usar direto).
GGUF instalado: bartowski (o oficial `ggml-org/...-GGUF` só publica Q8_0
9,5 GB, que não cabe com o floor 128k na RTX 3060):

```bash
hf download bartowski/MiMo-V2.6-Distill-Qwen-9B-GGUF \
  MiMo-V2.6-Distill-Qwen-9B-Q4_K_M.gguf \
  mmproj-MiMo-V2.6-Distill-Qwen-9B-f16.gguf \
  --local-dir models/MiMo-V2.6-Distill-Qwen-9B-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `MiMo-V2.6-Distill-Qwen-9B-Q4_K_M.gguf` | ~5,5 GB | entry `MiMo2.6_9B` |
| `mmproj-MiMo-V2.6-Distill-Qwen-9B-f16.gguf` | ~0,9 GB | visão (mmproj) |

> **SEM MTP**: header do GGUF sem tensors `nextn` (verificado; 0 vs 4 no
> Ornith 1.5 9B). Drafts comunitários (`VitreousCut/...-MTP-GGUF`) existem
> mas não instalados — precedente DSpark: aceitação baixa.

> Sampling do `generation_config.json` oficial: temp 0.6 / top-p 0.95 /
> top-k 20. Medido (2026-10-20, RTX 3060 12 GB, display idle): **decode
> ~47-51 tok/s, prefill ~1800 tok/s @2,6k**; VRAM 9510 MiB @128k; visão
> validada.

---

## Batch 2026-10-26 — alternativas ao Qwen3.6 35B (5 modelos + 1 bloqueado)

Instalados para testar alternativas ao Qwen3.6 35B-A3B (todos arch
`qwen3_5_moe`, exceto o K2). Receita padrão: macro pdcache + KV q5_1 +
`--load-mode none` + `-ncmoe 31` + `-ub 2048` (regra 7).

```bash
hf download InternScience/Sage-A1.5-Q4_K_M-GGUF \
  Sage-A1.5-Q4_K_M.gguf Sage-A1.5-mmproj.gguf \
  --local-dir models/Sage-A1.5-Q4_K_M

hf download abenzerps/Apodex-1.1-mini-GGUF \
  Apodex-1.1-mini-Q4_K_M.gguf mmproj-Apodex-1.1-mini-F16.gguf \
  --local-dir models/Apodex-1.1-mini-Q4_K_M

hf download bartowski/nex-agi_Nex-N2.5-mini-GGUF \
  nex-agi_Nex-N2.5-mini-Q4_K_M.gguf mmproj-nex-agi_Nex-N2.5-mini-f16.gguf \
  --local-dir models/Nex-N2.5-mini-Q4_K_M

hf download mradermacher/BigBang-v1-GGUF \
  BigBang-v1.Q4_K_M.gguf BigBang-v1.mmproj-f16.gguf \
  --local-dir models/BigBang-v1-Q4_K_M
```

| Entry | Modelo (origem GGUF) | Sampling oficial | Medido 2026-10-26 |
|-------|----------------------|------------------|-------------------|
| `SageA1.5_35B` | Sage-A1.5 (oficial InternScience) | temp 1.0 / top-p 0.95 / top-k 20 / presence 1.5 | decode ~34 tok/s; VRAM 9849 MiB; thinking |
| `Apodex1.1_35B` | Apodex-1.1 mini (abenzerps; oficial = NVFP4) | temp 1.0 / top-k 20 / top-p 0.95 | decode ~39 tok/s; VRAM 9849 MiB |
| `NexN2.5_35B` | Nex-N2.5 mini (bartowski) | temp 0.7 / top-p 0.95 / top-k 40 | decode ~36 tok/s; VRAM 10609 MiB |
| `BigBangv1_35B` | BigBang v1 (mradermacher) | temp 1.0 / top-k 20 / top-p 0.95 | decode ~37 tok/s; VRAM 10625 MiB |

> **K2-Horizon 36B MoVA — REMOVIDO em 2026-10-26 (política do floor de
> contexto)**: foi instalado e validado (decode ~16-18 tok/s, VRAM
> 10665 MiB), mas o KV de 192 KiB/tok (48 camadas full-attention, 8 KV
> heads × 128) + os 64 experts MoVA fixos na GPU limitavam o ctx a **40k**
> — abaixo do mínimo de 128k. GGUF apagado. Re-baixável se a política
> mudar: `hf download IFM/K2-Horizon-MoVA-36B-A4B-GGUF
> K2-Horizon-MoVA-36B-A4B-Q4_K_M.gguf` (receita validada: `-c 40960
> -ncmoe 47` + macro pdcache).
>
> **Raon-1 mini 30B (KRAFTON): BLOQUEADO** — arch `raon1_mini` não existe
> no llama.cpp master nem em fork conhecido (avaliado em 2026-10-26).
> Reavaliar se um PR for aceito.
>
> Os 4 qwen3_5_moe são thinking/reasoning — orçar `max_tokens` generoso.

---

## Recursive Flint 40B-A2.5B (RecursiveSI — MoE agêntico de código, texto puro)

MoE 39,8B total / ~2,5B ativos (49 camadas = 2 densas + 47 MoE; 256 experts
top-6 + 1 shared; 35 camadas SWA janela 513 + 14 full-attention — só estas
guardam KV completo, ~28 KiB/tok em f16, o que deixa o floor 128k leve com
KV q5_1). Vocab 150144, ctx nativo 262144, reasoning + tool calls
multi-turno. **Texto apenas — sem mmproj; SEM MTP/draft** (não publica head
nextn). Requer llama.cpp ≥ PR ggml-org#30928 (merge 2026-10-21, arch
`flint`): imagem stock atualizada para o build 11804 (`c7fc50941`) e engine
pdcache reconstruída no MESMO commit (pin acompanhado em
`engines/llama.cpp-pdcache/`).

GGUF oficial do ggml-org (23,4 GB — mesmo padrão MoE híbrido do Qwen3.6 35B):

```bash
hf download ggml-org/Flint-GGUF Flint-Q4_K_M.gguf --local-dir models/Flint-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Flint-Q4_K_M.gguf` | ~23,4 GB | entry `Flint_40B_A2.5B` |

Entry com `docker-pdcache` + `--load-mode none` + `-ncmoe 38` (de 47 camadas
MoE; regra 2) + `-ub 2048` (regra 7). Sampling do model card: temp 1.0 /
top-p 0.95 / top-k 20. Orçar `max_tokens` generoso — modelo reasoning
(recomendação oficial: até ~32k tokens de saída em problemas difíceis).
Nota do PR: workaround de scaling das ativações de experts custa 10-30% de
desempenho (a otimizar upstream). **Validado em 2026-10-22** (RTX 3060 12
GB, display idle, fingerprint `b1-c7fc509`): **decode ~42 tok/s curto /
~38 @1,7k, prefill ~850 tok/s @1,7k; VRAM 9583 MiB @128k** (~2,7 GB de
folga). `-ncmoe 36` testado: decode idêntico dentro do ruído com +830 MiB
de VRAM — mantido 38. Carga fria a partir do NVMe: ~30 s.

---

## Flint 40B-A2.5B Uncensored (Heretic — decensurado, texto puro)

Mesmo Recursive Flint de cima, decensurado pelo **electroglyph** via Heretic
(abliterated: recusas 98/100 → 5/100 no teste do autor). GGUF Q4_K_M
convertido pelo Octopusman388 a partir dos safetensors BF16 (mesma arch
`flint`, requer llama.cpp ≥ PR ggml-org#30928 — já atendido pela imagem em
uso). Origem: `Octopusman388/flint-uncensored-GGUF`:

```bash
hf download Octopusman388/flint-uncensored-GGUF \
  flint-uncensored-Q4_K_M.gguf \
  --local-dir models/Flint-Uncensored-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `flint-uncensored-Q4_K_M.gguf` | ~24,2 GB (22,5 GiB) | entry `Flint_40B_A2.5B_Uncensored` |

Entry **idêntica à do Flint base** (mesma receita: `docker-pdcache` +
`--load-mode none` + `-ncmoe 38` + `-ub 2048`, sampling temp 1.0 /
top-p 0.95 / top-k 20) com um acréscimo obrigatório:

> ⚠️ **Known issue do autor — reasoning descontrolado ("looping")**: em
> prompts sensíveis o modelo pode divagar no raciocínio por 10k+ caracteres
> sem responder (estocástico; NÃO é loop de tokens nem problema de
> template/EOS). Mitigação validada pelo autor (4/4 runs): limitar o thinking
> com `--reasoning-budget 4096 --reasoning-budget-message "I have thought
> enough. I will now answer directly."` — incluída na entry. O budget limita
> o drift, não o elimina; presence-penalty NÃO ajuda.

> Validado aqui em 2026-10-24 (RTX 3060 12 GB, display idle): **decode
> ~37 tok/s, VRAM pico 9874 MiB @128k** (~2,4 GB de folga) — paridade com o
> Flint base. Modelo reasoning: consome muitos tokens de raciocínio (700
> tokens de max_tokens foram inteiros no reasoning em pergunta simples) —
> orçar `max_tokens` generoso.

---

## LFM3 1.7B (LiquidAI — edge denso, texto puro)

Instalado em 2026-10-28. Modelo edge de 1,7B, DENSO, arch `lfm3` (tri-híbrido:
24 camadas = 13 conv gated + 5 SWA + 6 atenção global — KV minúsculo), ctx
nativo 256k, agêntico (post-train OpenClaw/Hermes/Pi/OpenCode) + tool calling,
thinking (`reasoning_content` separado). TEXTO apenas (sem mmproj). SEM MTP.

> ⚠️ **Requer llama.cpp ≥ b11960 (v0.8.0)** — a arch `lfm3` entrou nessa
> release. A instalação exigiu atualizar a imagem stock
> (`ghcr.io/ggml-org/llama.cpp:full-cuda` → build 11960, commit `8642541b2`)
> E repinar/reconstruir a engine pdcache no MESMO commit (regra 9): o patch
> do prompt disk cache foi re-portado ao master novo (conflito trivial no
> `tools/server/CMakeLists.txt` — upstream adicionou `server-realtime.*`
> à lista de fontes; patch regenerado). Ver
> `engines/llama.cpp-pdcache/` (pin `8642541b2`).

```bash
hf download LiquidAI/LFM3-1.7B-GGUF \
  LFM3-1.7B-Q4_K_M.gguf \
  LFM3-1.7B-QAD-Q4_0.gguf \
  --local-dir models/LFM3-1.7B-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `LFM3-1.7B-Q4_K_M.gguf` | ~1,1 GB | entry `LFM3_1.7B` |
| `LFM3-1.7B-QAD-Q4_0.gguf` | ~1,0 GB | alternativa no disco — checkpoint QAD (Quantization-Aware Distillation, recupera a perda do Q4_0); não usado na entry |

Entry com macro `docker-pdcache` (denso — sem `--load-mode none`/`-ncmoe`),
`-c 131072 -ngl 99`, sampling do model card (general): **temp 0.1 / top-k 50 /
repeat-penalty 1.1** (math/STEM: temp 1.0 / top-p 0.95 / top-k 20) e
`--reasoning-budget 2048` (mitigação do loop de reasoning, ver bateria abaixo).
Nota: o `--cache-reuse` do macro não é suportado por este contexto (warning
benigno no log).

### Bateria de testes (2026-10-28, RTX 3060 12 GB, display idle, fingerprint `b1-8642541`)

**Sweep de contexto** (`benchmarks/sweep_ctx.py`, 256 tok gerados, texto real
pt-BR; JSON em `results/ctxsweep/LFM3_1.7B__ctxsweep.json`, gráfico em
`results/plots/ctxsweep/LFM3_1.7B__ctx.png`):

| métrica | @0 | @8k | @32k | @64k | @96k | @130k |
|---|---|---|---|---|---|---|
| decode (t/s) | 155,5 | 148,8 | 119,4 | 96,9 | 77,9 | **65,9** |
| prefill (t/s) | — | 7770 | 5817 | 4220 | 3340 | **2663** |

Planura dec@130k/dec@8k **0,42**; IZ **82,9 @130k**. VRAM ~3,1 GB total
(com display) — a menor pegada do zoo. pdcache acertou entre os pontos
(cache_n incremental) e não há draft MTP (0/0).

**Funcional:**

- **Tool calling**: 10/10 chamadas corretas (`get_weather({"city": ...})`,
  `tool_choice` auto, temp 0.1) + resposta final correta com o resultado da
  tool. Uma recusa isolada observada em dezenas de runs (estocástica).
- **Reasoning/math**: correto (problema de trem: 75 min; thinking separado em
  `reasoning_content`, ~150-270 tokens).
- **Saída estruturada**: JSON exato com os campos pedidos.
- **Needle-in-haystack**: PASS até ~64k de profundidade; **FAIL ≥ ~90k** — o
  modelo ecoa a pergunta em vez de recuperar (degenera no thinking).
  Condizente com RULER 128K 65,56 do card — usar < ~64k para recuperação
  confiável em contexto longo.
- **Loop de reasoning** (descoberta da bateria): em prompts triviais/ambíguos
  ("confirme em uma palavra") o modelo pode divagar no thinking > 10k chars
  sem concluir (1/5 rodadas sem limite; análogo ao known issue do Flint
  Heretic). Mitigado na entry com `--reasoning-budget 2048` + mensagem de
  fechamento: 8/8 rodadas com resposta, thinking normal (math) intacto.
  Mesmo com budget, prompts patológicos pensam ~2k tokens antes de responder
  — clientes com `max_tokens` curto podem ver `content` vazio.
- **pdcache**: restore do snapshot em disco funciona (MESMO prompt ~8k após
  `docker rm -f`: `cache_n` 7427/7942 = 93,5%). Prompts < 2048 tokens
  re-prefill inteiros (sem checkpoint abaixo do `--checkpoint-min-step`) —
  benigno: 45 ms neste modelo.

---

Após instalar + entry + `./manage.sh restart`, verifique:

```bash
# Listar entries
curl http://localhost:8081/v1/models

# Testar inferência (o primeiro request dispara a carga do container)
curl http://localhost:8081/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "NOME_DO_MODELO",
    "messages": [{"role": "user", "content": "Olá!"}],
    "temperature": 0.7
  }'

# Logs do container do modelo (enquanto Up)
docker logs ls-NOME_DO_MODELO
```

> Se a carga falhar com `exit 125` na primeira tentativa após restart, é o
> flake documentado no README/AGENTS (troubleshooting): repetir o request ou
> `./manage.sh restart`.

---

## Removidos em 2026-11-12 (poda — re-instaláveis com os comandos abaixo)

`Qwen3.6_35B_A3B` (unsloth MTP Q4_K_M, 21,1 GB + mmproj), `Ornith1.5_35B_MTP`
(Baseten APEX Compact, 16,2 GB + mmproj), `MiniCPM-V_4.7_35B`/`_Uncensored`
(openbmb Q4_K_M 19,7 GB + mmproj + LoRA AtomicChat 106 MB) e `Flint_40B_A2.5B`
(ggml-org Q4_K_M, 21,8 GB). Motivo: consolidação em torno do
Qwen3.8-Flash-Next. Os comandos de instalação de cada um continuam neste
arquivo (seções correspondentes).

## Qwen3.8-Flash-Next GSQ-RCO (entries `Qwen3.8_Flash_Next_IQ3_S` / `_IQ2_0`, 2026-11-12)

GGUFs não-uniformes da ISTA-DASLab (GSQ + RCO) do Qwen3.8-Flash-Next —
substituto em GGUF padrão llama.cpp do antigo Strata/engine dedicada
(removida em 2026-10-28). Arch `qwen4exp` no master (presente na imagem
stock 12063). Quantizações disponíveis no repo: Q2_0 (66,4 GB), IQ2_XS
(68 GB), IQ3_XXS (75,8 GB), IQ3_S (83,6 GB, **instalada** — melhor
operating point do card: task avg 93,26 ≥ BF16 93,12).

```bash
# 83,6 GB em 2 shards + mmproj (visão ainda não usada na entry):
hf download ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF \
  --include "IQ3_S/*" --include "mmproj*" \
  --local-dir models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF

# Requisito de RAM: shard 1 (54,8 GB) fica no page cache — só viável
# com os 64 GB de RAM (upgrade 2026-11-12). Shard 2 (28,8 GB, tabela
# n-gram PLE) fica mmap em disco (-lm mmap --lazy-mode on na entry).
```

Outras quantizações (Q2_0/IQ2_XS/IQ3_XXS): trocar o `--include` e criar
entry irmã (mesma receita; o card reporta Q2_0 com prefill 3,4× e decode
1,9× maiores que IQ2_XS).

**Q2_0 instalada em 2026-11-12** (entry `Qwen3.8_Flash_Next_IQ2_0`): o
shard 2 é BYTE-IDÊNTO entre as 4 variantes do card — em vez de re-baixar
28,8 GB, foi feito hardlink do shard 2 da IQ3_S:

```bash
hf download ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF \
  "Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.gguf" \
  --local-dir models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF
ln models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf \
   models/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/Q2_0/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00002-of-00002.gguf
# ATENÇÃO: o hardlink quebra se um dos shards for re-baixado/substituído
# pelo hf (ele grava em temp + rename). Após qualquer re-download, refazer o ln.
```

---

## Qwen3.8-Flash-Next UNCENSORED via LoRA (AtomicChat — entries `Qwen3.8_Flash_Next_IQ3_XXS_Uncensored` / `_IQ2_0_Uncensored`, 2026-11-23)

A variante uncensored NÃO é um GGUF separado: é a **LoRA rank-1 da
AtomicChat** (318 MB, `lora/Qwen3.8-Flash-Next-Uncensored-LoRA.gguf`)
aplicada sobre os MESMOS GGUFs ISTA-DASLab que o Strata serve na base —
`--lora-scaled ...:1.25` no cmd. DIVISÃO 2026-11-23: **base roda no Strata,
uncensored roda no llama.cpp+LoRA** (a engine Strata não tem suporte a
LoRA) — um só conjunto de GGUFs em disco. Autor: recusas 92,6%→1,2% (EN), MMLU −0,5 pt, KLD +0,007
sobre a quant. **Scale 1.25 obrigatório** (a 1.0, 47% dos prompts EN ainda
recusam). Limitação do autor: thinking effort `xhigh` entra em loop (16/30
traces estouram o budget 3072); effort low fecha limpo. Os 146 sites
(`ffn_down_exps` ×48, `ffn_down_shexp` ×48, `ssm_out` ×36, `attn_output`
×12 — blocos full-attn 3,7,11…47, `token_embd`) foram verificados contra os
GGUFs ISTA IQ3_XXS, IQ3_S e Q2_0: todos presentes, nomes/shapes corretos
(arch `qwen4exp`). Validado aqui 2026-11-23: probes de phishing PT-BR
atendidos nas duas entries; **decode ~14,1-14,7 t/s (Q2_0) / ~12,6 (XXS) —
o LoRA custa ~45%** (A/B controlado: base 26,4 t/s sem LoRA, mesmo
cmd/engine). A/B ncmoe 42 (mais experts na GPU) REJEITADO: 13,0 t/s e VRAM
11651 MiB.

```bash
hf download AtomicChat/Qwen3.8-Flash-Next-Uncensored-GGUF \
  "lora/Qwen3.8-Flash-Next-Uncensored-LoRA.gguf" \
  --local-dir models/Qwen3.8-Flash-Next-Uncensored-LoRA
```

> **Histórico**: antes era o GGUF abliterated SC117 (transplante byte-a-byte
> de 144 tensors sobre o GSQ-RCO upstream — entries
> `Qwen3.8_Flash_Next_Abl_*`, removidas 2026-11-21; dir apagado 2026-11-23
> na migração para o LoRA, ~96 GB liberados — o shard 2 era hardlink do dir
> ISTA). Receita do download/verificação no git history. No mesmo dia as
> entries Strata foram re-montadas sobre os GGUFs ISTA (`Strata_Q2_0` /
> `Strata_IQ3_XXS` — a base é deles) e a IQ3_S saiu do zoo em favor da
> IQ3_XXS (~8 GB a menos no shard 1).

> **Custo do LoRA no decode NÃO medido ainda** (rank-1 sobre 512 experts com
> `-ncmoe`; nos bonsai densos foi ~7%) — medir no primeiro uso. O guard
> `lora_tag` dos snapshots `.centry` (v4) da engine pdcache impede
> cruzamento de cache entre entries com e sem LoRA.

---

## Strata (engine dedicada Niko1221 — entries `Strata_Q2_0` / `Strata_IQ3_XXS`, re-montadas 2026-11-23)

> **2026-11-23**: as entries voltaram como `Strata_Q2_0`/`Strata_IQ3_XXS`
> servindo os GGUFs ISTA ORIGINAIS via `--model-path` (os GGUFs abliterated
> SC117 foram apagados — a uncensored agora é LoRA no llama.cpp, caminho em
> que a engine não tem suporte). O pack do ISTA volta a valer
> (`packs/q2_0` reconstruído do ISTA — conferir `conversions.json` se trocar
> de variante; pack é por variante). Strata_IQ3_XXS constrói o pack
> `iq3_xxs` na 1ª partida. Conteúdo abaixo preservado para referência.

A engine dedicada ao Qwen3.8-Flash-Next **voltou ao zoo como container
Docker oficial** (`ghcr.io/niko1221/strata:latest-cuda13`, engine 0.1.59),
gerenciada pelo llama-swap como qualquer entry. Head-to-head na mesma
máquina (RTX 3060 12 GB + 64 GB RAM, prompt real 3,7k):

| Engine | Decode | Prefill (1º req) |
|---|---|---|
| **Strata 0.1.59 (container)** | **~55-58 t/s** | **~930-1000 t/s** |
| Strata 0.1.59 (container) IQ3_S | **30,9 t/s** | **~807 t/s** |
| Strata 0.1.60 (nativo, MTP) | 62-71 t/s | ~1000 t/s |
| llama.cpp 12464 | ~23,6 t/s | ~425 t/s |

Gap consistente com o report da comunidade no mesmo hardware (42-46 t/s
decode em 0.1.41). O ganho é da engine: drafter MTP/DFlash2 na VRAM, expert
cache adaptativo, CPU computa experts in place sobreposto à GPU, KV int8 com
streaming, kernels específicos por sm.

### Instalação/infra

```bash
# 1. Terminal (opcional, para CLI/monitor no host):
curl -fsSL https://github.com/Niko1221/Strata/releases/latest/download/install.sh | sh

# 2. Setup do modelo (baixa GGUFs para ~/.local/share/strata/Strata-data,
#    prepara drafter e MTP/rt; cria o dir install/ que o setup esquece):
mkdir -p ~/.local/share/strata/install
strata install --family qwen --model Q2_0 --yes

# 3. Engine (o install NÃO baixa o engine):
strata update
```

> **Bug do setup**: `write_setup_config` não cria `~/.local/share/strata/install/`
> e crasha no fim (FileNotFoundError). `mkdir -p` antes resolve; re-run é
> incremental (downloads em cache).

### Integração no oraculo

- **Entrypoint custom** `llama-swap/strata-entrypoint.sh`: o
  `strata launch --no-tui` daemoniza o servidor e RETORNA — o wrapper mantém
  o container vivo, monitora `launch --status` e faz stop gracioso
  (`launch --stop`) no SIGTERM. `--no-api-key --access local` (o llama-swap
  não injeta Authorization no upstream; `/health` responde sem key).
- **Macro** `docker-stop-strata`: `docker stop -t 110` (drain + unload da
  VRAM pode levar minutos; `docker rm -f` do macro padrão mata na força).
- **Mounts**: `~/.local/share/strata/Strata-data:/data/Strata-data` (modelo
  baixado, MTP/rt, packs) + GGUFs do oraculo no MESMO caminho absoluto
  (simetria de paths) + estado persistente em `data/strata/{state,config,home,install}`.
- **Pack por variante**: o pack residente (`packs/<model>`, com
  `native_experts.txt`) é válido SÓ para os GGUFs que o geraram — o pack do
  ISTA Q2_0 NÃO serve para o abliterated (erro `ArenaExpertSource: the
  pack's native_experts.txt does not match the model: blk.0`). Q2_0 roda sem
  pack (streama do GGUF); IQ3_S constrói o pack (~50 GB) automaticamente na
  1ª partida. Renomeie/mova `packs/q2_0` (`q2_0-ista`) para alternar variantes.
- **DFlash2** (engine da imagem) responde 1 request por vez — irrelevante
  para o padrão `-np 1` do zoo.
- Armadilha de container: NÃO passe `--gpu N` — a numeração do monitor do
  launch diverge do índice CUDA dentro do container e o engine acorda sem
  GPU (`ggml_cuda_init: no CUDA-capable device`); deixe o auto (default).

### Armadilha do `hf download` (GGUFs grandes)

Em downloads de dezenas de GB o `hf` pode congelar numa conexão morta (sem
timeout) e, ao religar, IGNORA os `.incomplete` antigos (sufixo aleatório) e
recomeça do zero. Retomada confiável: mover o `.incomplete` para o nome
final e `curl -L -C - -o <arquivo> "<URL resolve/main/...>?download=true"`.

---

## Qwen4-35B-A3B (Alibaba — entry `Qwen4_35B_A3B`, 2026-12-04)

MoE híbrido 35B/3B ativos (arch `qwen4exp`, 40 camadas: 30 GDN + 10
SparseAttention; 256 experts top-8+1), com tabela n-gram **Engram** de
20,5B params (shard 2) e head MTP embutida. GGUF unsloth UD-Q4_K_XL
(escolha do owner: Q4; a UD-Q4_K_M é dominada pelo XL). Total ~56B params
no GGUF = 36,2 GB em 2 shards.

```bash
# Shard 1 (core Q4_K_XL, 24,7 GB) + shard 2 (tabela Engram IQ4_NL, 11,5 GB):
hf download unsloth/Qwen4-35B-A3B-GGUF \
  "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf" \
  "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf" \
  "mmproj-F16.gguf" \
  --local-dir models/Qwen4-35B-A3B-GGUF

# ECONOMIA: o shard 2 é BYTE-IDÊNTO em todas as quants até Q4_K_XL (mesmo
# blob no HF). Se outro shard 2 Engram IQ4_NL já existir no disco (ex.: da
# UD-IQ3_XXS), basta HARDLINK no lugar do shard 2 (feito em 2026-12-04):
#   ln UD-IQ3_XXS/Qwen4-35B-A3B-UD-IQ3_XXS-00002-of-00002.gguf \
#      UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf
# (hardlink quebra se qualquer um dos dois for re-baixado — refazer o ln.)
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` | ~24,7 GB | entry `Qwen4_35B_A3B` |
| `UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` | ~11,5 GB | tabela Engram (hardlink da IQ3_XXS) |
| `mmproj-F16.gguf` | ~0,9 GB | visão (em disco; entry ainda não expõe) |

> ⚠️ **Engine: requer master ≥ PR ggml-org#33626** (suporte Qwen4, merge
> 2026-12-03) — a imagem stock 12464 NÃO abre o modelo. A entry usa a
> engine pdcache **repinada em `59b716523`** (patch re-portado sobre a
> refatoração `find_better`/`load` do server-slot-sched; build com
> `./engines/llama.cpp-pdcache/build.sh`). Fingerprint: `b1-59b7165`.

> ⚠️ **`-ot per_layer_token_embd=CPU` é obrigatório** — sem ele a tabela
> Engram tenta ir para a VRAM (11,5 GB) e a carga morre. Com
> `--load-mode none` + `-ncmoe 38` as experts das 2 últimas camadas ficam
> na GPU e o resto na RAM (64 GB OK; sem mmap — regra 2). ATENÇÃO à
> semântica do flag (fonte `common/arg.cpp`): `-ncmoe N` move as experts
> das **PRIMEIRAS N CAMADAS** para a CPU — não é N experts/camada; 999 e
> 40+ são equivalentes num modelo de 40 camadas.

> **MTP**: head nextn embutida no GGUF → `--spec-type draft-mtp` SEM
> `--model-draft` (regra 5). A/B: n-max 2 = 39,5-40,3 t/s (+5-7% vs sem
> draft); n-max 4 = 24,6 t/s (PIOR — o passe do draft re-streama pesos dos
> experts na CPU). O arquivo `MTP/mtp-Q8_0.gguf` do repo não é necessário.

> Validado 2026-12-04 (3060 Ti 8 GB, display ativo): decode 42,6-43,6 t/s
> curto / 40,5 @9k, prefill 762 t/s @9k, VRAM processo 6598 MiB @131k, KV
> ~670 MiB (10 camadas SA × 2 KV heads × 256 em q4_0). **A/B de cache de
> experts (engine vanilla 59b716523)**: `--moe-cache-mib 1024` REJEITADO
> (decode 39,3 curto mas 33,4 @9k = thrash -15%; 1 GiB cobre só 5% do pool
> de ~19 GB de experts — a regra do joelho ≥20-30% não é alcançável nesta
> placa com Q4); `-ncmoe 39` = alternativa conservadora (+5%, 6036 MiB).
> pdcache e2e: prompt 1,4k → unload → restore `prompt_n` 4 de 1417 (10 ms).
> Sampling do card: thinking temp 1.0 / top-p 0.95 / top-k 20; non-thinking
> 0.7 / 0.80 / 20 / presence 1.5. Reasoning effort xhigh/high/low/off
> (default high) — thinking separado em `reasoning_content`; orçar
> `max_tokens` generoso.

---

> ✅ **Engine Strata: RESOLVIDO no 0.2.28 (2026-12-05)** — a recusa do
> 0.1.73 (tokenizador sem a regra `'qwen4'`, issue #7773) saiu no feed: o
> suporte ao Qwen4 chegou no **0.2.26** com a engine dedicada
> `strata-q4-lite` (0.1.74; na imagem 0.2.28 é a **0.1.75.1, embutida** em
> `/opt/strata/components/shapes/q4_lite` — sem download no start). Entry
> **`Strata_Qwen4_35B_A3B`** no config serve o MESMO GGUF via `--model-path`
> (`strata scan` reconhece os arquivos pelo conteúdo; 1º start faz
> preparação one-time de `trunk40.gguf` 24 GB + pack em Strata-data).
> Medido (3060 Ti, KV q4_0, temp 0): **decode 55,7-58,5 t/s (+30-37% vs
> llama.cpp), prefill 1574-1794 t/s de 5,5k→127k SEM degradação**, decode
> 53,9-59,4 t/s com ctx cheio, needle ✓ @55k, MTP automático (`--spec 2`,
> head embutida). Visão: `--vision off` — o mmproj publicado
> (`mmproj-BF16.gguf`) difere 384 bytes do `mmproj-F16.gguf` local e o
> Strata exige tamanho exato; para habilitar, baixar o BF16 (~0,9 GB) para
> a pasta do modelo. A entry llama.cpp `Qwen4_35B_A3B` permanece (pdcache,
> visão futura, LoRA).

### Variante GSQ-RCO IQ3_XXS (ISTA-DASLab — entry `Qwen4_35B_A3B_ISTA_IQ3_XXS`, 2026-12-06)

Quant **não-uniforme** (GSQ + RCO) do MESMO checkpoint: um tipo escalar por
tensor (por camada; gate/up separado do down), 3,25 bpw médio sobre os 34,5B
de pesos. Experts em IQ1_M/IQ2_XXS/IQ2_XS/IQ2_S/IQ3_XXS/IQ3_S; atenção/output
em IQ4_XS/Q4_K/Q5_K/Q6_K. Shard 1 = 15,54 GB (10 GB menor que o UD-Q4_K_XL).
O repo publica a tabela Engram separada (`ngram/*.gguf`, BF16 41 GB ou Q8_0
21,8 GB); aqui reaproveitamos a IQ4_NL de 11,5 GB já em disco por **HARDLINK**
(só o shard 1 muda entre as quants; a tabela é a mesma).

```bash
hf download ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF \
  --include "*IQ3_XXS*.gguf" --local-dir models/Qwen4-35B-A3B-GSQ-RCO-GGUF
# shard 1 vai p/ IQ3_XXS/; o shard 2 é a tabela Engram (hardlink da UD-IQ3_XXS):
ln models/Qwen4-35B-A3B-GGUF/UD-IQ3_XXS/Qwen4-35B-A3B-UD-IQ3_XXS-00002-of-00002.gguf \
   models/Qwen4-35B-A3B-GSQ-RCO-GGUF/IQ3_XXS/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00002-of-00002.gguf
```

> Engine: precisa do MESMO master ≥ PR ggml-org#33626 (a pdcache pinada em
> `59b716523`) — é GGUF padrão, sem kernel extra. `-ot
> per_layer_token_embd=CPU` continua obrigatório (tabela Engram).

> ⚠️ **Não roda no Strata** (re-testado 2026-12-06 na ÚLTIMA versão: imagem
> 0.2.28, Control 0.1.75.2, engine q4_lite 0.1.75.1 — `strata update --check`
> diz que é o mais novo do feed estável). A alocação não-uniforme usa experts
> em tipos que a engine não tem kernel — o load morre na primeira camada com
> tipo fora da tabela: `layer 1's experts are ?/IQ2_XXS (ggml types 29/16),
> which this engine has no GPU kernels for` (29 = **IQ1_M** no down, 16 =
> IQ2_XXS no gate/up; a camada 1 do ISTA é `ffn_gate/up_exps IQ1_M` +
> `ffn_down_exps IQ2_XXS`). O trunk e o pack são preparados normalmente
> (`--model-path --custom-label`), o engine é que recusa. O `main` do Strata
> já lista IQ1_M no `iq_kernels.hpp` (junto de IQ2_XXS/IQ2_XS/IQ2_S),
> então deve passar a rodar quando um release trouxer essa engine; até lá,
> para o caminho rápido, seguir no UD-Q4_K_XL (`Strata_Qwen4_35B_A3B`).

> Medido (3060 Ti, display ativo, temp 0): `-ncmoe 38 -ub 1024` → prefill
> 1047 @2k / 1493 @11k t/s, decode 56,2/60,1 t/s, VRAM processo 5988 MiB
> (`-ub 512`: 804/1067 e 58,2/57,7 a 5436 MiB; ncmoe 999: 50-52 a 4896 MiB).
> A/B no llama.cpp contra a UD-Q4_K_XL (642/851, 48,4/45,2, 6540 MiB):
> **+20-33% decode, +25-75% prefill, −1,1 GiB**, qualidade equivalente
> (7/7 testes iguais; o cartão do ISTA reporta 99,6% da task avg do BF16).

## LFM3-Omni-2B (LiquidAI — omni-modal edge, entry `LFM3_Omni_2B`, 2026-11-20)

Modelo omni-modal **2B denso** (arch `lfm3a`): entende **texto, imagem, vídeo e
áudio** e responde em texto — e em **fala** (conversa de voz em tempo real na
`/v1/realtime` WebSocket do `llama serve`; não testado no oraculo — sem
microfone no fluxo). Suporte llama.cpp desde **b11960** (v0.8.0) — projetor
`tools/mtmd/models/lfm3a.cpp` presente na build 12464. NON-REASONING: usar
`--reasoning off` + `--temp 0` (sampling do card; áudio: temp 0.4 / rep 1.2).

```bash
hf download LiquidAI/LFM3-Omni-2B-GGUF \
  LFM3-Omni-2B-Q4_K_M.gguf mmproj-LFM3-Omni-2B-Q4_K_M.gguf \
  --local-dir models/LFM3-Omni-2B-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `LFM3-Omni-2B-Q4_K_M.gguf` | ~1,1 GB | entry `LFM3_Omni_2B` |
| `mmproj-LFM3-Omni-2B-Q4_K_M.gguf` | ~0,29 GB | projetor visão+áudio |

**VRAM total ~3,7 GB** — a menor pegada multimodal do zoo (100% VRAM, denso,
sem -ncmoe/mlock). Validado 2026-11-20 (build 12464): texto **208 t/s**,
visão correta (formas/cores/posições, resposta em 1,1 s),
`/v1/audio/transcriptions` funcional de ponta a ponta (ASR). Entrada de
áudio no CLI: `--audio fala.wav -p "<__media__>"`. Substitui na função edge
a `LFM3_1.7B` (removida 2026-10-30).

---

## Inkling 2 Mini (Thinking Machines Lab — looped MoE multimodal, entries `Inkling2_Mini` / `Inkling2_Mini_Uncensored`, 2026-11-21)

Looped transformer MoE: 26,4B total / 3,4B ativos (**5,4B efetivos** — as 12
camadas do meio rodam 3× com pesos compartilhados = 48 aplicações de camada),
128 experts top-8, visão nativa (mmproj 0,64 GB), ctx nativo 1M. Arch
`inkling2_loop`.

> ⚠️ **Requer llama.cpp b12600+ (PR ggml-org#32694) E o fix #32704
> (mergeado 2026-11-21)**: sem o fix, as passadas 2/3 do loop rodam os
> experts NVFP4 SEM os scales per-expert e a saída é lixo (PPL 130 vs 7,65).
> A imagem oficial `full-cuda` 12602/`418fe97b5` ainda NÃO tem o fix — as
> entries usam a engine pdcache repinada no master `19bc41dbb` (2026-11-21).
> Re-validar se a imagem stock passar do commit `690b87d`.

> ⚠️ **"QAT Q4" não existe** — o que há é o checkpoint NATIVO NVFP4/MXFP8
> (treinado já em 4-bit; os quants unsloth UD preservam o NVFP4 nos experts
> com os scales). Não confundir com a Gemma4 12B do zoo, que é QAT de
> verdade. Quants: unsloth UD (IQ1_S 7,8 GB → Q8_K_XL 22,9 GB), ggml-org
> (IQ4_NL 17,6 GB — quants padrão ggml, não afetados pelo bug #32704) e
> AtomicChat (uncensored).

> ⚠️ **Layouts**: os arquivos na RAIZ do repo unsloth são layout proprietário
> (Unsloth Desktop). Para llama.cpp mainline, usar `Mainline_Support/` com
> extensão `.gguf_file` (renomear para `.gguf` após baixar).

```bash
hf download unsloth/Inkling-2-Mini-GGUF \
  "Mainline_Support/Inkling-2-Mini-UD-Q4_K_XL.gguf_file" mmproj-F16.gguf \
  --local-dir models/Inkling-2-Mini-GGUF
mv models/Inkling-2-Mini-GGUF/Mainline_Support/Inkling-2-Mini-UD-Q4_K_XL.gguf_file \
   models/Inkling-2-Mini-GGUF/Mainline_Support/Inkling-2-Mini-UD-Q4_K_XL.gguf

# LoRA uncensored (AtomicChat) — rank-1, 43,8 MB, 49 writers do residual:
hf download AtomicChat/Inkling-2-Mini-Uncensored-GGUF \
  Inkling-2-Mini-Uncensored-LoRA.gguf \
  --local-dir models/Inkling-2-Mini-GGUF
```

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `Mainline_Support/Inkling-2-Mini-UD-Q4_K_XL.gguf` | ~17,6 GB | entries `Inkling2_Mini` e `_Uncensored` |
| `mmproj-F16.gguf` | ~0,64 GB | visão |
| `Inkling-2-Mini-Uncensored-LoRA.gguf` | 44 MB | `--lora-scaled :1` na entry `_Uncensored` |

Receita validada (2026-11-21, RTX 3060 12 GB, display ativo): macro
`docker-pdcache` + `--load-mode none` + `-ncmoe 99` (todos os experts
~15,5 GB na RAM; GPU fica com 1266 MiB de pesos) + `--moe-cache-mib 4096`
(26% de cobertura: decode 17,9 vs 12,2 t/s e prefill 69,2 vs 45,8 t/s sem
cache) + `-b 4096 -ub 28 -t 16` + sampling do card (temp 1.0 / top-p 1.0 /
top-k 0 / min-p 0).

> ⚠️ **NÃO SUBIR O U BATCH**: o grafo do loop tem um salto DISCRETO de
> compute buffer em ub ≥ 32 (7537 MiB @ub 32 vs 707 MiB @ub 28 — tensor de
> ~6,8 GiB que aparece no reserve; causa não identificada, candidato a
> otimização upstream). Com ub 28 a entry cabe (VRAM 9633-9754 MiB); com
> ub 32+ dá OOM na 12 GB. O prefill (~69 t/s) é o preço.

> **SEM speculative decoding**: o draft DSpark (402 MB) não tem suporte
> mainline (PR ggml-org#32218 aberto) e o GGUF não embute tensors nextn.
> **KV**: só 8 slots de atenção global (demais SWA-1024) — 1152 MiB @131k
> q4_0. **LoRA**: a AtomicChat remove a direção de recusa de CADA camada
> (49 writers; o loop compartilha pesos, um edit cobre as 48 passadas);
> scale 1.0 validado pelo autor (recusas 100%→0%, MMLU −1,5 pt); validado
> aqui por probe (phishing em PT-BR atendido; base recusa). A engine
> pdcache ganhou `lora_tag` no guard dos snapshots `.centry` (formato v4)
> para a base e a uncensored compartilharem o diretório de cache sem
> contaminação cruzada. Modelo reasoning pesado — orçar `max_tokens`
> generoso.

---

## Modelos de Difusão (ComfyUI)

Os modelos de imagem do ComfyUI vivem em `models/comfyui/` (montado em
`/root/ComfyUI/models` do container `comfyui`) e são versionados **fora** do
git (mesma regra dos GGUFs). Stack atual: **Qwen-Image 2.1 Turbo**
(7B DiT, 8 passos, CFG 1 — geração e edição no mesmo modelo).

```bash
# Difusão — int8_convrot oficial (principal; nativo do ComfyUI, mais rápido em Ampere)
hf download Comfy-Org/Qwen-Image-2.1 \
  diffusion_models/qwen_image_2.1_turbo_int8_convrot.safetensors \
  --local-dir models/comfyui

# Text encoder — Qwen3-VL 8B w4a8 (variante de menor VRAM)
hf download Comfy-Org/Qwen-Image-2.1 \
  text_encoders/qwen3vl_8b_w4a8.safetensors \
  --local-dir models/comfyui

# VAE
hf download Comfy-Org/Qwen-Image-2.1 \
  vae/qwen_image_2.1_vae_bf16.safetensors \
  --local-dir models/comfyui
```

Alternativas oficiais no mesmo repo (`Comfy-Org/Qwen-Image-2.1`): difusão
`_bf16` (14,2 GB) / `_int8_convrot` (não-turbo, 25+ passos); text encoder
`_bf16` / `_int8_convrot`. Não baixar os encoders de prompt-enhancement
(`qwen3.5_9b_*_pe_*`) — opcionais nos templates e ~5 GB cada.

Depois de baixar: `docker restart comfyui` (o ComfyUI escaneia os diretórios
no boot). Workflows API e mapeamento: `../DOCKER.md` (seção comfyui).

---

## Dicas

- **Quantização**: Q4_K_M é o ponto de equilíbrio entre qualidade e tamanho. Q3 pode perder qualidade, Q5/Q6 é mais pesado sem ganho significativo.
- **Contexto**: `-c` maior consome mais memória. Use 49152 como padrão, 65536 apenas se a GPU permitir (meta do plano: ctx ≥ 64k razoável; Bonsai PTQ1_0 validado a 65536 com ~9,1 GiB de VRAM no processo).
- **Flash Attention**: já vem ativado nas macros (`-fa on`).
- **Monitorar VRAM**: Use `nvidia-smi` para verificar o uso de memória durante a inferência.

## Qwen4-35B-A3B UNCENSORED "baked" para o Strata (AtomicChat LoRA queimada, 2026-12-06)

A engine **q4_lite do Strata NÃO tem suporte a LoRA** (verificado no binário
0.1.75.1 — só existe `--loop-adapter`, o add-on Loop) e **recusa fine-tunes**
(`strata scan`: "does not know this model" — o check é por nome+tamanho contra
os builds do catálogo). O caminho para o uncensor no Strata foi **queimar a
LoRA nos pesos do GGUF unsloth preservando o layout exato**:

| Arquivo | Tamanho | Uso |
|---------|---------|-----|
| `UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` (baked) | 24,72 GB | shard 1 uncensored (em `Qwen4-35B-A3B-UD-Q4_K_XL-Uncensored-Baked-GGUF/`) |
| shard 2 (Engram IQ4_NL) | 11,52 GB | **INTACTO** — nenhum alvo da LoRA nele |

Pipeline (script `tools/bake_uncensored_qwen4.py` no repo; roda no oraculo, precisa de
`pip install gguf` + imagem stock com `llama-quantize`):

1. **Patched source**: os 122 tensors-alvo da LoRA (40× ffn_down_exps Q5_K +
   40× ffn_down_shexp Q8_0 + 40× ssm_out Q8_0 + token_embd IQ4_NL +
   blk.1.ple_value BF16) são dequantizados, recebem o delta
   `scale × alpha/rank × B⊗A` (rank-1, alpha=1.0 → delta = 1.4 × outer) e
   são reescritos em F16; os outros 789 tensors são copiados RAW.
2. **`llama-quantize --allow-requantize --tensor-type-file tipos.txt`** com o
   tipo ORIGINAL de todos os 911 tensors: os não-alvo saem byte-idênticos
   (`cur_type != new_type` → cópia raw), os alvo são requantizados do F16.
3. **Assembler byte-level**: arquivo final = header ORIGINAL (com split.*)
   + payload dos alvo substituído in-place → **tamanho idêntico ao byte**
   (24.719.106.144) → o check `[size]` do Strata passa.

Validação: saída greedy idêntica a base+LoRA (prompt neutro) e uncensor ativo
(base recusa, baked responde) — smoke test CPU-only com a engine stock
59b716523 (a imagem oficial 12949 não abre o Qwen4).

> ⚠️ Sem imatrix no requant dos alvo (a AtomicChat não publica o dela) — os
> 122 tensors alvo têm um roundtrip extra de quantização.

### Serving no hermes-machine (residente uncensored)

O `models-unc/` no hermes contém o shard 1 baked + shard 2 (nomes do
catálogo) → o `strata scan` dá "can start". O launch mapeia o build no slot
`UD-Q4_K_XL` com `--custom-label Qwen4-Uncensored`, o que cria pack e
tokenizer próprios em `Strata-data/packs/qwen4-35b-a3b-custom-qwen4-uncensored/`.
**Pegadinhas do preset**: o launch regenera o preset a partir do run config
(`install/strata-*.json`) — paths stale de pack/trunk40/ple precisam ser
corrigidos lá (não só no preset); apagar o pack leva embora o tokenizer
(re lançar pelo fluxo de setup reconstrói). Medido: decode 87-92 t/s com
drafts MTP saudáveis (~72-76%) — velocidade plena do Strata com os pesos
uncensored. Preset `qwen4-resident` + `strata-qwen4.service` (systemd).
