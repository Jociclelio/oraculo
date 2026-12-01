#!/usr/bin/env python3
"""
wa-ia-bridge — ponte WhatsApp ("mensagem para mim mesmo") ↔ OpenWebUI.

Fluxo:
  Você manda "!ia <pergunta>" no seu próprio chat
  → openwa dispara webhook para cá
  → remove a macro e adiciona a pergunta como mensagem num chat REAL do
    Open WebUI (criado na 1ª vez, título "WhatsApp 🤖", persistido na UI)
  → consulta o modelo com o histórico completo do chat
  → salva a resposta no chat do Open WebUI E responde no WhatsApp como
    "🤖 *resposta em negrito*"

Comandos:
  !ia <pergunta>   — pergunta à IA (com contexto da conversa)
  !ia reset        — começa uma conversa nova no Open WebUI (a antiga fica na UI)
"""

import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).parent
CONFIG_PATH = Path(os.environ.get("WIA_CONFIG", str(BASE_DIR / "config.json")))
LOG_PATH = Path(os.environ.get("WIA_LOG", str(BASE_DIR / "bridge.log")))
CFG = json.loads(CONFIG_PATH.read_text())

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_PATH), logging.StreamHandler()],
)
log = logging.getLogger("wa-ia-bridge")

_turn_lock = threading.Lock()   # serializa turnos (histórico vem do chat no O.WUI)
AWARE_MARKER = "🤖"             # prefixo das respostas da IA (guarda anti-loop)
RESUME_MARKER = "📋"            # prefixo dos resumos (guarda anti-loop)

# Cache de ids já processados — o chat "Eu Mesmo" chega por 2 webhooks
_seen: set[str] = set()
_seen_lock = threading.Lock()


# ─────────────────────────── HTTP helpers ───────────────────────────
def http_json(url: str, payload: dict | None = None, headers: dict | None = None,
              method: str | None = None, timeout: int = 120):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"))
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode(errors="replace")
            try:
                return resp.status, json.loads(body)
            except json.JSONDecodeError:
                return resp.status, body
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode(errors="replace"))
        except Exception:
            return e.code, {}
    except Exception as e:
        return 0, {"error": f"{type(e).__name__}: {e}"}


def save_config():
    CONFIG_PATH.write_text(json.dumps(CFG, indent=2, ensure_ascii=False))


# ─────────────────────────── Open WebUI (chat real) ───────────────────────────
def owui_headers():
    return {"Authorization": f"Bearer {CFG['openwebui']['api_key']}"}


def owui_ensure_chat() -> str:
    """Cria o chat no Open WebUI se ainda não existe; salva o id no config."""
    owui = CFG["openwebui"]
    chat_id = owui.get("chat_id")
    if chat_id:
        status, _ = http_json(f"{owui['base_url']}/api/v1/chats/{chat_id}",
                              headers=owui_headers())
        if status == 200:
            return chat_id
        log.warning("chat_id %s não existe mais — criando novo", chat_id)

    status, resp = http_json(
        f"{owui['base_url']}/api/v1/chats/new",
        {"chat": {"title": owui.get("chat_title", "WhatsApp 🤖"),
                  "messages": [], "models": [owui["model"]]}},
        headers=owui_headers(),
    )
    if status not in (200, 201) or not isinstance(resp, dict) or "id" not in resp:
        raise RuntimeError(f"falha ao criar chat no Open WebUI (HTTP {status})")
    CFG["openwebui"]["chat_id"] = resp["id"]
    save_config()
    log.info("Chat criado no Open WebUI: %s", resp["id"])
    return resp["id"]


def owui_load_messages(chat_id: str) -> tuple[dict, list]:
    """Retorna (objeto chat inteiro, messages) do chat do Open WebUI."""
    status, resp = http_json(f"{CFG['openwebui']['base_url']}/api/v1/chats/{chat_id}",
                             headers=owui_headers())
    if status != 200 or not isinstance(resp, dict):
        raise RuntimeError(f"falha ao ler chat {chat_id} (HTTP {status})")
    return resp, resp.get("chat", {}).get("messages") or []


def owui_save_messages(chat_obj: dict, messages: list):
    inner = dict(chat_obj.get("chat") or {})
    inner["messages"] = messages
    status, _ = http_json(f"{CFG['openwebui']['base_url']}/api/v1/chats/{chat_obj['id']}",
                          {"chat": inner}, headers=owui_headers())
    if status not in (200, 201):
        log.warning("não salvou o chat no Open WebUI (HTTP %s)", status)


def owui_complete(messages: list) -> str:
    owui = CFG["openwebui"]
    payload_msgs = [{"role": "system", "content": owui["system_prompt"]}]
    payload_msgs += messages[-owui.get("max_history", 40):]
    status, resp = http_json(
        f"{owui['base_url']}/api/chat/completions",
        {"model": owui["model"], "messages": payload_msgs, "stream": False},
        headers=owui_headers(),
        timeout=180,
    )
    if status != 200 or not isinstance(resp, dict):
        raise RuntimeError(f"Open WebUI respondeu HTTP {status}")
    return resp["choices"][0]["message"]["content"].strip()


# ─────────────────────────── WhatsApp ───────────────────────────
def openwa_post(path: str, payload: dict, timeout: int = 60):
    return http_json(f"{CFG['openwa']['base_url']}/api{path}", payload,
                     {"X-API-Key": CFG["openwa"]["api_key"]}, timeout=timeout)


# ─────────────────────────── Formatação WhatsApp ───────────────────────────
def md_to_wa(text: str) -> str:
    """Converte markdown (resposta padrão de LLM) para formatação do WhatsApp:
    *negrito*, _itálico_, ~tachado~, ```mono```, listas com '-', URLs diretas."""
    # links [texto](url) → texto: url
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"\1: \2", text)
    # títulos # → linha em negrito
    text = re.sub(r"(?m)^#{1,6}\s*(.+?)\s*#*\s*$", r"*\1*", text)
    # separadores de tabela / réguas horizontais fora
    text = re.sub(r"(?m)^\s*\|?[\s:|-]{3,}\|?\s*$", "", text)
    # linhas de tabela | a | b | → lista "a — b"
    text = re.sub(r"(?m)^\s*\|(.+)\|[ \t]*$",
                  lambda m: "- " + " — ".join(p.strip() for p in m.group(1).split("|")),
                  text)
    # negrito+itálico ***/*** antes dos simples
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"*_\1_*", text, flags=re.S)
    text = re.sub(r"___(.+?)___", r"_\1_", text, flags=re.S)
    # negrito ** → *
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text, flags=re.S)
    # itálico __ → _
    text = re.sub(r"__(.+?)__", r"_\1_", text, flags=re.S)
    # tachado ~~ → ~
    text = re.sub(r"~~(.+?)~~", r"~\1~", text)
    # bullets markdown '* ' → '- ' (o '*' solto quebra o pareamento de negrito)
    text = re.sub(r"(?m)^(\s*)\*\s+", r"\1- ", text)
    return text.strip()


def wa_ai(text: str) -> str:
    """Resposta da IA: prefixo identificador + formatação WhatsApp."""
    return f"{AWARE_MARKER} {md_to_wa(text)}"


def wa_bold(text: str) -> str:
    """Formata em negrito p/ WhatsApp, protegendo * já presentes no texto."""
    safe = text.replace("*", "＊")
    return f"{AWARE_MARKER} *{safe}*"


def send_chat(chat_id: str, text: str):
    sid = CFG["openwa"]["session_id"]
    status, resp = openwa_post(f"/sessions/{sid}/messages/send-text",
                               {"chatId": chat_id, "text": text})
    if status not in (200, 201):
        log.error("Falha ao enviar p/ %s (%s): %s", chat_id, status, str(resp)[:300])
    else:
        log.info("Mensagem enviada p/ %s", chat_id)


def send_self(text: str):
    send_chat(CFG["openwa"]["self_chat_ids"][0], text)


# ─────────────────────────── Transcrição do dia ───────────────────────────
def today_transcript(chat_id: str) -> tuple[list, str] | None:
    """Busca o histórico (paginado — a API devolve no máx. 100 por chamada)
    e monta a transcrição das mensagens de hoje.

    Retorna (linhas, transcrição) ou None se a busca falhou.
    """
    import datetime

    max_msgs = CFG.get("resume", {}).get("max_messages", 400)
    max_chars = CFG.get("resume", {}).get("max_chars_per_msg", 300)

    sid = CFG["openwa"]["session_id"]
    base = f"{CFG['openwa']['base_url']}/api/sessions/{sid}/messages/{chat_id}/history"
    hdr = {"X-API-Key": CFG["openwa"]["api_key"]}

    tz = datetime.datetime.now().astimezone().tzinfo
    midnight = datetime.datetime.now(tz).replace(hour=0, minute=0, second=0,
                                                 microsecond=0).timestamp()

    msgs: list[dict] = []
    offset = 0
    while offset < max_msgs:
        status, page = http_json(f"{base}?limit=100&offset={offset}", headers=hdr,
                                 timeout=60)
        if status != 200 or not isinstance(page, list):
            return None
        msgs.extend(page)
        offset += len(page)
        # já cobriu hoje inteiro (as mensagens vêm do mais novo pro mais antigo)
        if len(page) < 100 or (page and min(m.get("timestamp", 0) for m in page) < midnight):
            break

    tz2 = datetime.datetime.now().astimezone().tzinfo
    lines = []
    for m in sorted((m for m in msgs if m.get("timestamp", 0) >= midnight),
                    key=lambda x: x.get("timestamp", 0)):
        who = "Eu" if m.get("fromMe") else (m.get("contact", {}).get("pushName")
                                            or m.get("author") or "?")
        body = (m.get("body") or f"[{m.get('type', '?')}]").strip()
        if body.startswith(AWARE_MARKER) or body.startswith(RESUME_MARKER):
            continue  # não inclui respostas/resumos da própria IA
        hhmm = datetime.datetime.fromtimestamp(m["timestamp"], tz2).strftime("%H:%M")
        lines.append(f"[{hhmm}] {who}: {body[:max_chars]}")
    return lines, "\n".join(lines)


# ─────────────────────────── !resume ───────────────────────────
def summarize_chat(chat_id: str):
    """Resumo das mensagens de hoje no chat, feito pela IA."""
    result = today_transcript(chat_id)
    if result is None:
        send_chat(chat_id, RESUME_MARKER + " *Não consegui buscar o histórico do chat.*")
        return
    lines, transcript = result

    if len(lines) < 3:
        send_chat(chat_id, RESUME_MARKER + " *" +
                  f"Poucas mensagens hoje ({len(lines)}). Nada relevante pra resumir.*")
        return

    log.info("!resume: %d mensagens hoje, %d caracteres", len(lines), len(transcript))

    owui = CFG["openwebui"]
    prompt = [
        {"role": "system", "content":
            "Você resume conversas de WhatsApp em português do Brasil. Produza um "
            "resumo objetivo e organizado: tópicos principais discutidos, decisões "
            "tomadas, links/recursos compartilhados e pendências/action items. "
            "Use no máximo 10 linhas. Não invente nada que não está na transcrição. "
            "FORMATAÇÃO DO WHATSAPP (obrigatória): negrito com *asterisco simples*, "
            "itálico com _underline_, listas com '- ' no início da linha. PROIBIDO "
            "markdown: nada de **negrito duplo**, títulos com #, tabelas ou "
            "[links](url) — escreva URLs diretas."},
        {"role": "user", "content":
            "Resuma a conversa abaixo (formato [HH:MM] Autor: texto):\n\n" + transcript},
    ]
    status, resp = http_json(
        f"{owui['base_url']}/api/chat/completions",
        {"model": owui["model"], "messages": prompt, "stream": False},
        headers=owui_headers(), timeout=180,
    )
    if status != 200 or not isinstance(resp, dict):
        send_chat(chat_id, RESUME_MARKER + f" *IA falhou ao resumir (HTTP {status}).*")
        return

    answer = resp["choices"][0]["message"]["content"].strip()
    header = f"Resumo de hoje ({len(lines)} mensagens):"
    send_chat(chat_id, f"{RESUME_MARKER} *{header}*\n{md_to_wa(answer)}")


# ─────────────────────────── !ia em outros chats (contexto do dia) ───────
def process_chat_question(chat_id: str, question: str):
    """!ia em chats que NÃO são o 'Eu Mesmo': contexto = mensagens de hoje
    do próprio chat. Efêmero — nada é gravado no Open WebUI."""
    result = today_transcript(chat_id)
    if result is None:
        send_chat(chat_id, AWARE_MARKER + " *Não consegui buscar o histórico do chat.*")
        return
    lines, transcript = result
    log.info("!ia contextual em %s: %d msgs de hoje como contexto", chat_id, len(lines))

    context_block = ""
    if lines:
        context_block = ("Transcrição das mensagens de hoje neste chat "
                         "(formato [HH:MM] Autor: texto):\n\n" + transcript +
                         "\n\n---\n\n")
    owui = CFG["openwebui"]
    prompt = [
        {"role": "system", "content":
            "Você é uma assistente pessoal respondendo no WhatsApp, dentro de um "
            "chat real. Responda em português do Brasil, de forma direta e concisa "
            "(até 3 parágrafos curtos). Use o contexto da conversa do chat quando "
            "for relevante para a pergunta; se não for, apenas responda à pergunta. "
            "Não invente conteúdo que não está no contexto. "
            "FORMATAÇÃO DO WHATSAPP (obrigatória): negrito com *asterisco simples*, "
            "itálico com _underline_, listas com '- ' no início da linha. PROIBIDO "
            "markdown: nada de **negrito duplo**, títulos com #, tabelas ou "
            "[links](url) — escreva URLs diretas."},
        {"role": "user", "content": context_block + "Pergunta: " + question},
    ]
    status, resp = http_json(
        f"{owui['base_url']}/api/chat/completions",
        {"model": owui["model"], "messages": prompt, "stream": False},
        headers=owui_headers(), timeout=180,
    )
    if status != 200 or not isinstance(resp, dict):
        send_chat(chat_id, AWARE_MARKER + f" *IA falhou (HTTP {status}).*")
        return
    send_chat(chat_id, wa_ai(resp["choices"][0]["message"]["content"].strip()))


# ─────────────────────────── Turno completo ───────────────────────────
def process_question(chat_id_wa: str, question: str):
    """Adiciona a pergunta ao chat do Open WebUI, consulta e responde."""
    chat_id = owui_ensure_chat()
    chat_obj, messages = owui_load_messages(chat_id)
    messages.append({"role": "user", "content": question})

    try:
        answer = owui_complete(messages)
    except Exception as e:
        log.exception("Erro na IA")
        send_self(wa_bold(f"Deu ruim ao falar com a IA: {e}"))
        return

    messages.append({"role": "assistant", "content": answer})
    owui_save_messages(chat_obj, messages)
    send_self(wa_ai(answer))


# ─────────────────────────── Webhook handler ───────────────────────────
def extract_message(event: str, data: dict) -> dict | None:
    """Acha o objeto de mensagem em vários formatos de payload possíveis."""
    for candidate in (data.get("message"), data.get("payload"), data, data.get("data")):
        if isinstance(candidate, dict) and ("body" in candidate or "text" in candidate):
            return candidate
    return None


def handle_event(event: str, data: dict):
    if not event.startswith("message."):
        return
    msg = extract_message(event, data)
    if not msg:
        log.warning("Payload sem mensagem reconhecível (%s): %s", event, str(data)[:400])
        return

    msg_id = msg.get("id") or ""
    if msg_id:
        with _seen_lock:
            if msg_id in _seen:
                return  # já processado (chat "Eu Mesmo" chega por 2 webhooks)
            _seen.add(msg_id)
            if len(_seen) > 5000:
                _seen.clear()
                _seen.add(msg_id)

    body = (msg.get("body") or msg.get("text") or "").strip()
    from_me = bool(msg.get("fromMe"))
    chat_id = msg.get("chatId") or msg.get("from") or ""
    macro = CFG["macro"]

    log.info("Evento %s | chat=%s | fromMe=%s | body=%.80r", event, chat_id, from_me, body)

    if not from_me:
        return
    if body.lstrip().startswith(AWARE_MARKER) or body.lstrip().startswith(RESUME_MARKER):
        return  # nunca reagir às próprias respostas da IA

    if body.startswith("!resume"):
        import threading
        threading.Thread(target=summarize_chat, args=(chat_id,), daemon=True).start()
        return

    if not body.startswith(macro):
        return

    question = body[len(macro):].strip()
    if not question:
        send_self(wa_bold("Use assim: !ia sua pergunta — ou !ia reset para conversa nova."))
        return
    if question.lower() in ("reset", "limpar", "resetar", "nova"):
        owui_ensure_chat()  # garante que o atual existe antes de "descartá-lo"
        CFG["openwebui"]["chat_id"] = ""
        save_config()
        new_id = owui_ensure_chat()
        log.info("Reset: conversa nova no Open WebUI %s (a antiga ficou na UI)", new_id)
        send_self(wa_bold("Conversa nova criada no Open WebUI (a antiga ficou no histórico da UI). ✅"))
        return

    # um turno por vez no chat persistente — histórico vem do Open WebUI
    if chat_id in CFG["openwa"]["self_chat_ids"]:
        with _turn_lock:
            process_question(chat_id, question)
    else:
        # outros chats: contexto = conversa do dia, efêmero
        import threading
        threading.Thread(target=process_chat_question, args=(chat_id, question),
                         daemon=True).start()


# ─────────────────────────── Servidor ───────────────────────────
class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode(errors="replace") if length else "{}"
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {"raw": raw}

        event = (self.headers.get("X-OpenWA-Event")
                 or self.headers.get("X-Webhook-Event")
                 or (data.get("event") if isinstance(data, dict) else "")
                 or "unknown")
        log.info("← POST %s | evento=%s", self.path, event)

        if self.path.rstrip("/") in ("/openwa", "/webhook"):
            try:
                handle_event(event, data if isinstance(data, dict) else {})
            except Exception:
                log.exception("Erro no handler")
            self._reply(200, {"ok": True})
        else:
            self._reply(404, {"error": "rota desconhecida"})

    def do_GET(self):
        if self.path.rstrip("/") == "/health":
            self._reply(200, {"ok": True, "macro": CFG["macro"],
                              "model": CFG["openwebui"]["model"],
                              "chat_id": CFG["openwebui"].get("chat_id", "")})
        else:
            self._reply(404, {"error": "rota desconhecida"})

    def _reply(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # silencia o log padrão verboso
        pass


if __name__ == "__main__":
    port = CFG["listen_port"]
    log.info("wa-ia-bridge iniciado na porta %s | macro=%r | modelo=%s",
             port, CFG["macro"], CFG["openwebui"]["model"])
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
