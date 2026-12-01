#!/usr/bin/env python3
"""convert_api_to_ui.py — converte workflows ComfyUI em formato API (o nosso
PARAM_*) para o formato FRONTEND (nodes[]/links[]), exigido pelo
`comfy workflow` do comfy-cli (set_workflow_slot do comfy-mcp oficial).

Por quê: o MCP oficial da Comfy-Org edita slots APENAS em workflows
frontend-format ("comfy workflow set-slot"), enquanto nossos templates
curados (generate_image.json / edit_image.json) são API-format — o formato
que o antigo mcp-comfyui (joenorton) executava direto.

Como: consulta o object_info do ComfyUI LIVE (gpu-shim :8188) para saber o
tipo/nome de cada input/output, e emite widgets_values em forma de DICT
nomeado — o comfy-cli projeta pelo catálogo (`_widgets_as_positional`),
então não há risco de ordem posicional. Inputs cujo valor é [id, slot] viram
links; todo o resto vira widget.

Uso:
    python3 convert_api_to_ui.py [arquivo.json ...]   # default: *.json exceto *.ui.json

Saída: <nome>.ui.json ao lado do original.
"""

import json
import sys
import urllib.request
import uuid
from pathlib import Path

OBJECT_INFO_URL = "http://127.0.0.1:8188"
WIDGET_SIZE = [340, 140]


def object_info(class_type: str) -> dict:
    with urllib.request.urlopen(f"{OBJECT_INFO_URL}/object_info/{class_type}", timeout=15) as r:
        return json.load(r)[class_type]


def convert(api: dict) -> dict:
    infos = {nid: object_info(n["class_type"]) for nid, n in api.items()}

    # ---- links ---------------------------------------------------------
    links, link_seq = [], 0
    node_links_in, node_links_out = {}, {}
    for nid, node in api.items():
        spec = infos[nid]["input"]
        order = infos[nid].get("input_order") or {
            "required": list(spec.get("required", {})),
            "optional": list(spec.get("optional", {})),
        }
        for sec in ("required", "optional"):
            for name in order.get(sec, []):
                val = node["inputs"].get(name)
                if isinstance(val, list) and len(val) == 2 and isinstance(val[0], (int, str)):
                    link_seq += 1
                    in_type = spec[sec][name][0] if name in spec.get(sec, {}) else "*"
                    links.append([link_seq, int(val[0]), int(val[1]), int(nid), name, in_type])
                    node_links_in.setdefault(int(nid), []).append(link_seq)
                    node_links_out.setdefault(int(val[0]), []).append(link_seq)

    # ---- nodes ---------------------------------------------------------
    nodes = []
    for order_i, (nid, node) in enumerate(api.items()):
        info = infos[nid]
        spec_all = {**info.get("input", {}).get("required", {}), **info.get("input", {}).get("optional", {})}
        order = info.get("input_order") or {"required": list(info["input"].get("required", {})),
                                            "optional": list(info["input"].get("optional", {}))}
        widget_names = [n for sec in ("required", "optional") for n in order.get(sec, [])
                        if not (isinstance(node["inputs"].get(n), list) and len(node["inputs"].get(n)) == 2)]
        widgets = {}
        for name in widget_names:
            val = node["inputs"].get(name)
            if val is None:
                continue
            if isinstance(val, str) and val.startswith("PARAM"):
                val = default_for(val)
            widgets[name] = val
            spec = spec_all.get(name) or []
            extra = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            if extra.get("control_after_generate"):
                widgets.setdefault("control_after_generate", "fixed")
        ct = node["class_type"]
        out_names = info.get("output_name") or [f"OUTPUT{i}" for i in range(len(info.get("output", [])))]
        out_types = info.get("output") or ["*"]
        nodes.append({
            "id": int(nid), "type": ct,
            "pos": [80 + (order_i % 3) * 380, 60 + (order_i // 3) * 220],
            "size": WIDGET_SIZE, "flags": {}, "order": order_i, "mode": 0,
            "inputs": [
                {"name": l[5 - 1], "type": l[5], "link": l[0]}
                for l in links if l[3] == int(nid)
            ],
            "outputs": [
                {"name": out_names[i], "type": out_types[i],
                 "links": [l[0] for l in links if l[1] == int(nid) and l[2] == i],
                 "slot_index": i}
                for i in range(len(out_types))
            ],
            "properties": {"Node name for S&R": ct},
            "widgets_values": widgets,
        })

    return {
        "id": str(uuid.uuid4()), "revision": 0,
        "last_node_id": max(int(n) for n in api),
        "last_link_id": link_seq,
        "nodes": nodes, "links": links,
        "groups": [], "config": {}, "extra": {}, "version": 0.4,
    }


NOTE = (
    "Template oraculo — Qwen-Image 2.1 Turbo int8 (t2i: 8 steps; edicao: "
    "referencias em <image_N>). Fluxo comfy-mcp:\n"
    "1. list_workflow_slots neste arquivo\n"
    "2. set_workflow_slot nos enderecos listados (prompt obrigatorio; seed "
    "aleatorio; para edicao, o arquivo de imagem precisa existir no input/ "
    "do ComfyUI)\n"
    "3. run_workflow(wait=true, timeout_seconds>=300 — o gpu-shim pode "
    "descarregar o LLM antes de gerar)\n"
    "4. fetch_outputs(prompt_id, out_dir='/workspace/outputs')\n"
    "NUNCA rode o .json API (PARAM_*) — ele e so referencia/rollback."
)

# Placeholders PARAM_* do API-format NÃO podem sobreviver na versão UI: o
# guard anti-corrupção do comfy-mcp (_flag_mispaired_slots) recusa escrever
# em slot cujo valor atual contradiz o tipo declarado — e uma string
# "PARAM_INT_WIDTH" num slot INT é exatamente isso. Defaults tipados:
PARAM_DEFAULTS = {
    "PARAM_INT_WIDTH": 1024,
    "PARAM_INT_HEIGHT": 1024,
    "PARAM_INT_SEED": 0,
    "PARAM_INT_STEPS": 8,
    "PARAM_INT_BATCH": 1,
}
PARAM_DEFAULT_STR = ""            # PARAM_PROMPT, PARAM_STR_*
PARAM_DEFAULT_COMBO = "placeholder.png"  # PARAM_IMAGE/PARAM_STR_IMAGE* (nome em input/)


def default_for(value: str) -> object:
    if value in PARAM_DEFAULTS:
        return PARAM_DEFAULTS[value]
    if "IMAGE" in value:
        return PARAM_DEFAULT_COMBO
    return PARAM_DEFAULT_STR


def add_note(ui: dict, x: float, y: float) -> dict:
    nid = ui["last_node_id"] + 1
    ui["last_node_id"] = nid
    ui["nodes"].append({
        "id": nid, "type": "Note", "pos": [x, y], "size": [420, 220],
        "flags": {}, "order": len(ui["nodes"]), "mode": 0,
        "inputs": [], "outputs": [],
        "properties": {"Node name for S&R": "Note"},
        "widgets_values": {"text": NOTE},
    })
    return ui


def main() -> None:
    paths = [Path(p) for p in sys.argv[1:]] or sorted(
        p for p in Path(__file__).parent.glob("*.json")
        if not p.name.endswith(".ui.json") and not p.name.endswith(".meta.json")
    )
    for path in paths:
        api = json.loads(path.read_text())
        if not isinstance(api, dict) or "nodes" in api:
            print(f"skip (não é API-format): {path.name}")
            continue
        ui = add_note(convert(api), 80, 60 + ((len(api) // 3) + 1) * 220)
        out = path.with_suffix(".ui.json")
        out.write_text(json.dumps(ui, indent=1, ensure_ascii=False))
        print(f"OK: {path.name} -> {out.name} ({len(ui['nodes'])} nodes, {len(ui['links'])} links)")


if __name__ == "__main__":
    main()
