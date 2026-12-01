#!/bin/bash
# manage.sh — gerencia a stack inteira (tudo em Docker):
#   1. llama-swap (proxy de modelos em 127.0.0.1:8081, container)
#   2. serviços auxiliares via docker compose (webui, terminal, searxng,
#      comfyui, mcp-playwright, mcp-memory, mcp-comfyui, openwa + docker-proxy)
#
# start = compose up -d (llama-swap + serviços) | stop = para tudo
# Os containers têm restart: always/unless-stopped, então o stack sobe
# SOZINHO no boot junto com o docker.service — este script é para controle
# manual (start/stop/restart, unload de VRAM, logs).

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

BIN="bin/llama-swap"
CONFIG="llama-swap/config.yaml"
SWAP_CONTAINER="llama-swap"
PORT=8081
STOP_TIMEOUT=10

# O llama-swap roda como container (docker-compose.yml). O binário é Go
# estático montado de bin/llama-swap via bind do repo em /home/jocic/oraculo.
is_running() {
  [ "$(docker inspect -f '{{.State.Running}}' "$SWAP_CONTAINER" 2>/dev/null)" = "true" ]
}

# --- serviços auxiliares (docker compose) ---------------------------------
# O compose tem restart policy própria, mas "desligar tudo" exige parar os
# containers: com restart: always/unless-stopped eles voltariam sozinhos no
# boot. O llama-swap também é um serviço do compose, mas tem controle fino
# próprio (`swap start|stop`) — por isso as listas abaixo o excluem.

# Serviços auxiliares que existem agora (running), sem llama-swap/hermes.
aux_services_up() {
  docker compose ps --services 2>/dev/null | grep -vx -e "$SWAP_CONTAINER" -e hermes || true
}

compose_up() {
  echo "Subindo o stack (docker compose up -d)..."
  if ! docker compose up -d; then
    echo "Erro: docker compose up -d falhou." >&2
    return 1
  fi
  docker compose ps
}

compose_down() {
  local svcs
  svcs="$(aux_services_up)"
  if [ -z "$svcs" ]; then
    echo "Serviços auxiliares já estão parados."
  else
    echo "Parando serviços auxiliares (docker compose stop)..."
    # shellcheck disable=SC2086
    docker compose stop $svcs
  fi
  # hermes fica fora do compose default (profile "hermes", gerenciado pelo
  # hermes-gate): o stop por lista não o alcança — parar explicitamente no
  # "tudo off"
  if [ "$(docker inspect -f '{{.State.Running}}' hermes 2>/dev/null)" = "true" ]; then
    echo "Parando hermes (gerenciado pelo hermes-gate)..."
    docker compose --profile hermes stop hermes
  fi
}

do_start() {
  start_llama_swap
  compose_up
  sync_opencode
}

start_llama_swap() {
  if [ ! -x "$BIN" ]; then
    echo "Erro: binário não encontrado em $BIN." >&2
    echo "Execute ./llama-swap/install.sh primeiro." >&2
    exit 1
  fi

  if [ ! -f "$CONFIG" ]; then
    echo "Erro: arquivo de configuração não encontrado: $CONFIG" >&2
    echo "O container llama-swap é iniciado com '-config /home/jocic/oraculo/llama-swap/config.yaml'." >&2
    exit 1
  fi

  if is_running; then
    echo "llama-swap já está em execução (container $SWAP_CONTAINER)."
  else
    echo "Subindo llama-swap (container $SWAP_CONTAINER, porta $PORT)..."
    if ! docker compose up -d "$SWAP_CONTAINER"; then
      echo "Erro: docker compose up -d $SWAP_CONTAINER falhou." >&2
      exit 1
    fi
  fi

  # Aguardar a porta responder: só então o proxy está realmente servindo
  # (o container pode estar "Up" antes de o listener abrir).
  local i
  for i in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:$PORT/v1/models" >/dev/null 2>&1; then
      echo "llama-swap ativo: container $SWAP_CONTAINER, log em 'docker logs -f $SWAP_CONTAINER'."
      echo "API: http://127.0.0.1:$PORT/v1/models"
      return 0
    fi
    # Se o container morreu (ex.: binário removido/corrompido), abortar já.
    if [ "$i" -ge 3 ] && ! is_running; then
      echo "Erro: container $SWAP_CONTAINER não está rodando." >&2
      echo "Últimas linhas do log:" >&2
      docker logs --tail 20 "$SWAP_CONTAINER" 2>&1 >&2 || true
      exit 1
    fi
    sleep 1
  done

  echo "Erro: porta $PORT não respondeu em 30 s (container $SWAP_CONTAINER)." >&2
  echo "Verifique: docker logs --tail 50 $SWAP_CONTAINER" >&2
  exit 1
}

do_stop() {
  stop_llama_swap
  compose_down
  # Os containers de modelo (ls-*) não pertencem ao compose: sem esta
  # limpeza eles sobrevivem ao restart como ÓRFÃOS (2026-10-14 — um Qwen de
  # 9,8 GB ficou residente, o proxy novo não o rastreava e toda carga nova
  # falhava com "upstream command exited prematurely" por falta de VRAM).
  remove_model_containers
}

# Remove containers de modelo (ls-*) órfãos ou ativos. Silencioso quando
# não há nenhum. Usado no stop (todo restart/stop) e como fallback no unload.
remove_model_containers() {
  local names
  # -a: pega também os parados (um container ls-* em Exited bloqueia a
  # próxima carga pelo nome, mesmo sem estar consumindo VRAM).
  names=$(docker ps -a --format "{{.Names}}" | grep "^ls-" || true)
  if [ -z "$names" ]; then
    return 0
  fi
  echo "$names" | while read -r c; do
    echo "Removendo container de modelo órfão/ativo $c..."
    docker rm -f "$c" >/dev/null
  done
}

stop_llama_swap() {
  if is_running; then
    echo "Parando llama-swap (container $SWAP_CONTAINER)..."
    docker compose stop -t "$STOP_TIMEOUT" "$SWAP_CONTAINER" >/dev/null || true
    echo "llama-swap parado."
  else
    echo "llama-swap não está em execução."
  fi

  # Também derruba containers de modelo: sem o proxy eles viram órfãos
  # retendo VRAM (ver comentário em do_stop). Cobre `swap stop/restart`.
  remove_model_containers
}

# Relatório de VRAM: total/usado/livre + processos compute ordenados por uso.
# Origem das medidas (2026-11-09, GPU idle): LLM ~10,4 GiB; ComfyUI 100-220
# MiB de contexto CUDA (piso que /free NÃO derruba); desktop
# (Hyprland+firefox+vesktop+terminais+ashell) ~540 MiB; reserva do driver
# ~320 MiB (só sai com `rmmod nvidia*`, isto é, sessão headless).
print_vram_report() {
  local total used free
  IFS=, read -r total used free < <(nvidia-smi --query-gpu=memory.total,memory.used,memory.free \
    --format=csv,noheader,nounits | head -1)
  total=${total// /}; used=${used// /}; free=${free// /}
  echo "VRAM: ${used} MiB usados / ${total} total — ${free} MiB livres"
  echo ""
  printf '  %-8s %10s  %s\n' PID MIB PROCESSO
  # pmon lista TODOS os processos da GPU (compute + gráficos). --query-compute-apps
  # omite Hyprland/browsers/terminais, que também consomem VRAM.
  local rows
  rows=$(nvidia-smi pmon -c 1 -s m 2>/dev/null \
    | awk '$1 ~ /^[0-9]+$/ {print $4, $2, $6}' | sort -rn)
  if [ -n "$rows" ]; then
    echo "$rows" | while read -r mib pid name; do
      printf '  %-8s %10s  %s\n' "$pid" "$mib" "$name"
    done
  else
    nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits \
      | sort -t, -k2 -rn \
      | while IFS=, read -r pid mib; do
          [ -n "$pid" ] || continue
          printf '  %-8s %10s  %s\n' "${pid// /}" "${mib// /}" \
            "$(ps -p "${pid// /}" -o comm= 2>/dev/null || echo '?')"
        done
  fi
}

do_vram() {
  print_vram_report
}

# Descoberta automática de modelos (estilo "listar o que existe"): escaneia
# models/ (GGUFs: shards, mmproj, drafts MTP, LoRAs) + o Strata-data nativo,
# cruza com as entries do config.yaml e reporta: entries ativas, o que está
# carregado agora, órfãos (GGUF sem entry) e entries quebradas (caminho
# inexistente). `--json` devolve o mesmo relatório machine-readable.
do_models() {
  python3 - "$SCRIPT_DIR" "$PORT" "${1:-}" <<'PY'
import json, re, subprocess, sys
from pathlib import Path

repo = Path(sys.argv[1]); port = sys.argv[2]; as_json = "--json" in sys.argv[3:]
try:
    import yaml
    cfg = yaml.safe_load((repo / "llama-swap/config.yaml").read_text()) or {}
except Exception as e:
    print(f"ERRO: config.yaml não parseou ({e}) — YAML inválido?", file=sys.stderr); sys.exit(1)

entries = cfg.get("models") or {}
macros  = cfg.get("macros") or {}

ENGINE_LABEL = {
    "docker-stock":   "llama.cpp stock",
    "docker-pdcache": "llama.cpp stock+pdcache",
    "docker-prismml": "PrismML",
}

def engine_of(cmd: str) -> str:
    if "niko1221/strata" in cmd: return "Strata (docker)"
    m = re.search(r"\$\{(docker-[a-z0-9-]+)\}", cmd)
    if m:
        if m.group(1) in ENGINE_LABEL: return ENGINE_LABEL[m.group(1)]
        mac = str(macros.get(m.group(1)) or "")
        # imagem = 1º token "nome:tag" que não seja IP/porta do -p
        for tok in re.findall(r"[A-Za-z0-9._/-]+:[A-Za-z0-9._-]+", mac):
            if not tok[0].isdigit(): return tok
        return m.group(1)
    im = re.search(r"ghcr\.io/\S+", cmd)
    return im.group(0) if im else "?"

def entry_refs(name: str, cmd: str):
    """(dir_no_models, role, caminho_host) — paths /models/X → repo/models/X."""
    refs = []
    def host(p: str):
        if p.startswith("/models/"): return repo / "models" / p[len("/models/"):]
        return Path(p)
    for pat, role in ((r"(?:^|\s)-m\s+(\S+)", "modelo"),
                      (r"--mmproj\s+(\S+)", "mmproj"),
                      (r"--lora(?:-scaled)?\s+(\S+?)(?::[\d.]+)?(?:\s|$)", "lora"),
                      (r"--model-path\s+(\S+)", "modelo")):
        for p in re.findall(pat, cmd):
            p = p.rstrip(":0123456789.") if role == "lora" else p
            hp = host(p)
            if "/models/" in str(hp) or str(repo / "models") in str(hp):
                try: top = hp.relative_to(repo / "models").parts[0]
                except ValueError: top = None
                if top: refs.append((top, role, hp))
            else:
                refs.append((None, role, hp))
    return refs

info = {}
for name, e in entries.items():
    cmd = str((e or {}).get("cmd") or "")
    refs = entry_refs(name, cmd)
    broken = [str(hp) for _, _, hp in refs if not hp.exists()]
    info[name] = {"engine": engine_of(cmd), "refs": refs, "broken": broken}

# --- scan do disco ---------------------------------------------------------
def human(n: int) -> str:
    for u in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or u == "GiB": return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024

models_dir = repo / "models"
dirs = {}
for top in sorted(models_dir.iterdir()):
    if not top.is_dir(): continue
    ggs = sorted(top.rglob("*.gguf"))
    if not ggs: continue
    kinds, quants, total, hard = set(), set(), 0, 0
    for f in ggs:
        st = f.stat(); total += st.st_size
        if st.st_nlink > 1: hard += 1
        n = f.name.lower()
        if n.startswith("mmproj"): kinds.add("mmproj")
        elif n.startswith("mtp") or "-mtp" in n: kinds.add("draft/mtp")
        elif "-00001-of-" in n: kinds.add("modelo")
        elif "lora" in n or "lora" in f.parent.name.lower(): kinds.add("lora")
        else: kinds.add("gguf")
        if f.parent != top: quants.add(f.parent.name)
    dirs[top.name] = {"size": total, "kinds": sorted(kinds),
                      "quants": sorted(quants), "hardlinks": hard, "used_by": []}

for name, d in info.items():
    for top, role, _ in d["refs"]:
        if top in dirs: dirs[top]["used_by"].append(f"{name}({role})")

# --- Strata-data nativo ----------------------------------------------------
strata_root = Path.home() / ".local/share/strata/Strata-data"
strata = []
if strata_root.is_dir():
    for sub in ("models", "packs", "mtp", "dflash2"):
        base = strata_root / sub
        if not base.is_dir(): continue
        for p in sorted(base.iterdir()):
            if p.is_dir():
                sz = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                strata.append((f"{sub}/{p.name}", sz))

# --- proxy: entries vivas + carregado agora --------------------------------
live, loaded = [], []
try:
    out = subprocess.run(["curl", "-fsS", "--max-time", "3",
                          f"http://127.0.0.1:{port}/v1/models"],
                         capture_output=True, text=True).stdout
    live = [m["id"] for m in json.loads(out)["data"]]
except Exception:
    pass
try:
    out = subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                         capture_output=True, text=True).stdout
    loaded = [n[3:] for n in out.split() if n.startswith("ls-")]
except Exception:
    pass

orphans = [d for d, v in dirs.items()
           if not v["used_by"] and d != "comfyui"]  # comfyui = pesos do ComfyUI, fora do zoo
broken  = {n: d["broken"] for n, d in info.items() if d["broken"]}

if as_json:
    print(json.dumps({"live": live, "loaded": loaded, "entries": {
                          n: {"engine": d["engine"], "broken": d["broken"]} for n, d in info.items()},
                      "dirs": dirs, "strata_data": strata, "orphans": orphans,
                      "broken_entries": broken}, ensure_ascii=False, indent=2))
    sys.exit(0)

# --- relatório -------------------------------------------------------------
print(f"== Proxy llama-swap (:{port}) ==")
print(f"  entries no config: {len(info)} | vivas no /v1/models: {len(live)}"
      + ("" if live else "  (proxy não respondeu?)"))
print(f"  carregado agora: {', '.join(loaded) if loaded else 'nenhum'}")
if set(live) - set(info): print(f"  ATENÇÃO vivas-fora-do-config: {sorted(set(live) - set(info))}")
print()
print("== Entries (config.yaml) ==")
w = max((len(n) for n in info), default=10)
for n in sorted(info):
    flag = " ✗ CAMINHO INEXISTENTE" if info[n]["broken"] else ""
    print(f"  {n:<{w}}  [{info[n]['engine']}]{flag}")
print()
print("== Descoberta em models/ ==")
print(f"  {'DIRETÓRIO':<50} {'TAMANHO':>9}  CONTEÚDO / ENTRIES QUE USAM")
for d, v in dirs.items():
    kinds = list(v["kinds"])
    # GGUF com head MTP enxertada usado como modelo principal (bonsai ada)
    if "draft/mtp" in kinds and any("(modelo)" in u for u in v["used_by"]):
        kinds[kinds.index("draft/mtp")] = "modelo(+MTP)"
    kinds = list(dict.fromkeys(kinds))  # dedupe preservando ordem
    cont = "+".join(kinds) + (f" [{','.join(v['quants'])}]" if v["quants"] else "")
    hl = f" ({v['hardlinks']} hardlink)" if v["hardlinks"] else ""
    if d == "comfyui":
        users = "pesos do ComfyUI (fora do zoo)"
    else:
        users = ", ".join(v["used_by"]) if v["used_by"] else "— ÓRFÃO (sem entry)"
    print(f"  {d:<50} {human(v['size']):>9}  {cont}{hl} → {users}")
if strata:
    print()
    print("== Strata-data nativo (~/.local/share/strata) ==")
    for p, sz in strata: print(f"  {p:<50} {human(sz):>9}")
if orphans:
    print()
    print("== Órfãos (GGUF sem nenhuma entry — candidatos a remoção) ==")
    for d in orphans: print(f"  {d}")
if broken:
    print()
    print("== Entries quebradas (caminho não existe no disco) ==")
    for n, ps in broken.items():
        for p in ps: print(f"  {n}: {p}")
PY
}

# Sincroniza o provider do oraculo no opencode.json (~/.config/opencode):
# regenera o mapa "models" do provider "vllm" (apontado ao llama-swap :8081)
# a partir das entries do config.yaml — preserva overrides manuais de entries
# que já existem, adiciona novas e remove as que saíram do config. O OpenCode
# watcha o arquivo e recarrega o seletor de modelos sem restart.
sync_opencode() {
  local f="$HOME/.config/opencode/opencode.json"
  [ -f "$f" ] || { echo "opencode.json não encontrado em $f — nada a fazer."; return 0; }
  python3 - "$SCRIPT_DIR" "$f" <<'PY'
import json, re, sys
from pathlib import Path

repo, cfg_path = Path(sys.argv[1]), Path(sys.argv[2])
PROVIDER = "vllm"  # runtime built-in do opencode com baseURL no llama-swap

import yaml
cfg = yaml.safe_load((repo / "llama-swap/config.yaml").read_text()) or {}
entries = cfg.get("models") or {}

def gen(name: str, e: dict) -> dict:
    cmd = str((e or {}).get("cmd") or "")
    m = (re.search(r"(?<![\w-])-c\s+(\d+)", cmd)
         or re.search(r"--context\s+(\d+)k", cmd))
    ctx = int(m.group(1)) if m and int(m.group(1)) > 1024 else int(m.group(1)) * 1024 if m else 131072
    mmproj = "--mmproj" in cmd
    out = {"name": name,
           "limit": {"context": ctx, "output": 16384},
           "tool_call": True,
           "reasoning": "--reasoning off" not in cmd,
           "temperature": True,
           "attachment": mmproj}
    if mmproj:
        out["modalities"] = {"input": ["text", "image"], "output": ["text"]}
    return out

try:
    doc = json.loads(cfg_path.read_text())
except Exception as e:
    print(f"ERRO: {cfg_path} não parseou como JSON ({e}) — sync abortado.", file=sys.stderr)
    sys.exit(1)

# aceita chave V1 ("provider") e V2 ("providers")
root = doc["providers"] if "providers" in doc else doc.get("provider")
if not isinstance(root, dict) or PROVIDER not in root:
    print(f"ERRO: provider '{PROVIDER}' não está no opencode.json — sync abortado.", file=sys.stderr)
    sys.exit(1)
prov = root[PROVIDER]
old = prov.get("models") or {}

merged = {}
for name in entries:
    if name in old:            # preserva overrides manuais (name, limit, ...)
        merged[name] = {**gen(name, entries[name]), **old[name]}
    else:
        merged[name] = gen(name, entries[name])

removed = sorted(set(old) - set(entries))
prov["models"] = dict(sorted(merged.items()))
cfg_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
print(f"opencode.json sincronizado: {len(merged)} modelos no provider '{PROVIDER}'"
      + (f" (removidos: {', '.join(removed)})" if removed else "") + ".")
PY
}

do_unload() {
  local hard="${1:-}"
  # Libera a VRAM dos modelos LLM antes de gerar imagens no ComfyUI.
  # Preferência: GET /unload do llama-swap (síncrono, ~0,5 s; o gpu-shim do
  # ComfyUI chama o mesmo endpoint a cada request). Fallback: docker rm -f.
  if curl -fsS --max-time 60 "http://127.0.0.1:$PORT/unload" >/dev/null 2>&1; then
    echo "llama-swap descarregou os modelos; VRAM liberada."
  elif [ -z "$(docker ps --format "{{.Names}}" | grep "^ls-" || true)" ]; then
    echo "Nenhum container de modelo (ls-*) em execução — VRAM já livre."
  else
    remove_model_containers
    echo "Containers de modelo removidos; VRAM liberada."
  fi

  [ "$hard" = "--hard" ] || return 0

  # --hard: derruba TAMBÉM o piso do ComfyUI. POST /free (com free_memory)
  # só devolve os pesos ao caching allocator — o contexto CUDA (~100-220
  # MiB) permanece; a única forma de zerar é matar o processo torch.
  echo ""
  echo "Modo --hard: parando o ComfyUI para liberar o contexto CUDA..."
  docker stop comfyui >/dev/null 2>&1 \
    && echo "ComfyUI parado (religar com: ./manage.sh services start)." \
    || echo "Aviso: ComfyUI já estava parado ou falhou ao parar."
  sleep 2
  echo ""
  print_vram_report
  echo ""
  echo "Restante não liberável em runtime: desktop (~540 MiB) + reserva do"
  echo "driver (~320 MiB). Teto prático sem o desktop: ~11,9 GiB de 12 GiB."
  echo "Para chegar lá, sair da sessão gráfica (TTY/SSH): systemctl isolate multi-user.target"
}

do_status() {
  local rc=0
  if is_running; then
    echo "llama-swap em execução (container $SWAP_CONTAINER), porta $PORT."
  else
    echo "llama-swap não está em execução."
    rc=1
  fi
  echo ""
  echo "Stack (docker compose ps):"
  docker compose ps
  exit "$rc"
}

do_logs() {
  # Logs do proxy em tempo real (o container escreve em stdout/stderr).
  docker logs -f --tail "${1:-200}" "$SWAP_CONTAINER" 2>&1
}

case "$1" in
  start)
    do_start
    ;;
  stop)
    do_stop
    ;;
  restart)
    do_stop
    do_start
    ;;
  status)
    do_status
    ;;
  unload)
    do_unload "$2"
    ;;
  vram)
    do_vram
    ;;
  models)
    do_models "$2"
    ;;
  swap)
    # Controle fino: só o llama-swap (não toca no compose).
    case "$2" in
      start)   start_llama_swap ;;
      stop)    stop_llama_swap ;;
      restart) stop_llama_swap; start_llama_swap ;;
      *) echo "Uso: $0 swap {start|stop|restart}" >&2; exit 1 ;;
    esac
    ;;
  services)
    # Controle fino: só os serviços auxiliares (não toca no llama-swap).
    case "$2" in
      start) compose_up ;;
      stop)  compose_down ;;
      *) echo "Uso: $0 services {start|stop}" >&2; exit 1 ;;
    esac
    ;;
  logs)
    do_logs "$2"
    ;;
  sync-opencode)
    sync_opencode
    ;;
  *)
    echo "Uso: $0 {start|stop|restart|status|unload|vram|models|logs|swap|services}"
    echo ""
    echo "  start            Inicia TUDO: llama-swap + docker compose up -d"
    echo "  stop             Desliga TUDO: llama-swap + serviços auxiliares"
    echo "  restart          Para e inicia novamente (tudo)"
    echo "  status           llama-swap + docker compose ps"
    echo "  unload           Descarrega modelos ls-* (libera VRAM p/ ComfyUI)"
    echo "  unload --hard    + para o ComfyUI (zera também o contexto CUDA ~150 MiB)"
    echo "  vram             Relatório de VRAM (total/usado/livre + processos)"
    echo "  models [--json]  Descoberta automática: escaneia models/ + Strata-data,"
    echo "                   cruza com o config (órfãos, entries quebradas)"
    echo "  sync-opencode    Regenera os modelos do oraculo no seletor do OpenCode"
    echo "  logs [N]         Logs do llama-swap em tempo real (últimas N linhas)"
    echo "  swap <sub>       Só o llama-swap: start|stop|restart"
    echo "  services <sub>   Só o compose (webui/terminal/searxng/comfyui/mcp/openwa): start|stop"
    exit 1
    ;;
esac
