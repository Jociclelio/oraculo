#!/usr/bin/env python3
"""Bake da LoRA AtomicChat (rank-1, alpha=1.0) no unsloth UD-Q4_K_XL shard 1.

Gera patched-shard1.gguf: tensors não-alvo RAW (bytes originais), alvo em F16
(dequant + delta scale 1.4). O llama-quantize depois requantiza os alvo para
os tipos originais; os não-alvo saem byte-idênticos (cur_type == new_type).

Convenções (verificadas empiricamente):
- t.shape  = ne do arquivo (ordem ggml); a validação do llama.cpp passa com ela
- t.data   = np view com shape REVERSA (convenção numpy do gguf-py)
- writer: escreve ne = reversed(np.shape) -> raw copies passam t.data direto;
  targets F16 idem (o merge é calculado na convenção numpy do t.data)
"""
import gguf, numpy as np, re
from gguf.quants import dequantize

SCALE = 1.4
LORA = 'models/Qwen4-35B-A3B-Uncensored-LoRA/Qwen4-35B-A3B-Uncensored-LoRA.gguf'
BASE = 'models/Qwen4-35B-A3B-GGUF/UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf'
OUT = 'bake-tmp/patched-shard1.gguf'

# ---- LoRA ----
lr = gguf.GGUFReader(LORA)
alpha = float(lr.fields['adapter.lora_alpha'].contents())
lora = {}
for t in lr.tensors:
    m = re.match(r'(.+)\.lora_([ab])$', t.name)
    if m:
        lora.setdefault(m.group(1), {})[m.group(2)] = t
print(f'LoRA: {len(lora)} sites, alpha={alpha}')

# ---- base shard 1 ----
br = gguf.GGUFReader(BASE)
arch_str = br.fields['general.architecture'].contents()
print(f'arch: {arch_str}')

align = 32
fa = br.fields.get('general.alignment')
if fa is not None:
    align = int(fa.contents())
print(f'alignment: {align}')

# KV copy — via contents() do gguf-py
V = gguf.GGUFValueType
def copy_kvs(writer, reader):
    for name, field in reader.fields.items():
        if name.startswith('GGUF.') or name == 'general.architecture':
            continue
        t = field.types[0]
        val = field.contents()
        if t == V.STRING:
            writer.add_string(name, val)
        elif t == V.FLOAT32:
            writer.add_float32(name, float(val))
        elif t == V.FLOAT64:
            writer.add_float64(name, float(val))
        elif t == V.UINT32:
            writer.add_uint32(name, int(val))
        elif t == V.INT32:
            writer.add_int32(name, int(val))
        elif t == V.UINT16:
            writer.add_uint16(name, int(val))
        elif t == V.INT16:
            writer.add_int16(name, int(val))
        elif t == V.UINT8:
            writer.add_uint8(name, int(val))
        elif t == V.INT8:
            writer.add_int8(name, int(val))
        elif t == V.UINT64:
            writer.add_uint64(name, int(val))
        elif t == V.INT64:
            writer.add_int64(name, int(val))
        elif t == V.BOOL:
            writer.add_bool(name, bool(val))
        elif t == V.ARRAY:
            writer.add_array(name, val)
        else:
            raise RuntimeError(f'KV type não suportado: {name} {t}')

w = gguf.GGUFWriter(OUT, arch_str)
w.data_alignment = align

# gguf-py não empacota arrays uint64/int64 (get_type -> INT32 sempre). Patch:
_np = np
_orig_get_type = gguf.GGUFValueType.get_type
def _get_type_fixed(val):
    # gguf-py devolve sempre INT32 p/ ints Python — big ints precisam de INT64/UINT64
    if isinstance(val, int) and not isinstance(val, bool) and abs(val) > 2147483647:
        return gguf.GGUFValueType.UINT64 if val > 0 else gguf.GGUFValueType.INT64
    return _orig_get_type(val)
gguf.GGUFValueType.get_type = staticmethod(_get_type_fixed)

copy_kvs(w, br)

n_target = 0
for t in br.tensors:
    site = t.name
    if site in lora:
        A = lora[site]['a'].data   # np, shape revertida
        B = lora[site]['b'].data
        rank = int(B.shape[-1])    # b->ne[0] = última dim numpy
        scale = SCALE * alpha / rank
        Wf = dequantize(t.data, t.tensor_type).astype(np.float32)
        if site == 'token_embd.weight':
            # W_np[t, e]; delta[t, e] = scale * a_np[t, 0] * b_np[e, 0]
            merged = Wf + scale * np.outer(A[:, 0], B[:, 0])
        elif Wf.ndim == 3:
            # W_np[e, i1, i0]; delta[e, i1, i0] = scale * a_np[e, 0, i0] * b_np[e, i1, 0]
            merged = Wf + scale * np.einsum('ek,ei->eik', A[:, 0, :], B[:, :, 0])
        else:
            # W_np[i1, i0]; delta[i1, i0] = scale * a_np[0, i0] * b_np[i1, 0]
            merged = Wf + scale * np.outer(B[:, 0], A[0, :])
        merged = merged.astype(np.float16)
        del Wf
        w.add_tensor(t.name, merged)
        n_target += 1
    else:
        w.add_tensor(t.name, t.data, raw_dtype=t.tensor_type if t.data.dtype == np.uint8 else None)

print(f'tensors: {len(br.tensors)} ({n_target} alvo em F16)')
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_tensors_to_file()
w.close()
print('OK:', OUT)
