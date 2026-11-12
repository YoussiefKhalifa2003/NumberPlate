"""Write a merged Qwen3 safetensors folder as a GGUF file Ollama can load.

Ollama 0.40 on Windows imports safetensors only through MLX (not shipped on Windows) and will not
quantize a GGUF at import, so the file is written and quantized here with the `gguf` package.

All metadata (architecture numbers, tokenizer vocabulary and merges, special tokens, chat template)
is copied from the GGUF that the stock `qwen3:8b` already uses: same architecture, same tokenizer.
Only the weights are ours. 2-D weights become Q8_0 (~8.7 GB, near lossless); norms stay F32.

    training/.venv/Scripts/python.exe -I training/to_gguf.py MERGED_DIR OUT.gguf [--base-ollama qwen3:8b] [--type q8_0]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import gguf
import numpy as np
import torch
from gguf import quants
from safetensors import safe_open

SKIP_KEYS = {"general.architecture", "general.file_type", "general.quantization_version", "general.name"}
QTYPES = {"q8_0": gguf.GGMLQuantizationType.Q8_0, "f16": gguf.GGMLQuantizationType.F16, "q4_0": gguf.GGMLQuantizationType.Q4_0}
FILE_TYPES = {"q8_0": gguf.LlamaFileType.MOSTLY_Q8_0, "f16": gguf.LlamaFileType.MOSTLY_F16, "q4_0": gguf.LlamaFileType.MOSTLY_Q4_0}


def stock_blob(model: str) -> Path:
    """The GGUF blob behind an installed Ollama model (its FROM line)."""
    text = subprocess.run(["ollama", "show", model, "--modelfile"], check=True, capture_output=True, text=True, encoding="utf-8").stdout
    m = re.search(r"^FROM (.+)$", text, re.MULTILINE)
    if not m:
        raise SystemExit(f"no FROM line for {model}")
    return Path(m.group(1).strip())


def copy_metadata(reader: gguf.GGUFReader, writer: gguf.GGUFWriter) -> None:
    for key, field in reader.fields.items():
        if key.startswith("GGUF.") or key in SKIP_KEYS:
            continue
        vtype = field.types[0]
        sub = field.types[1] if vtype == gguf.GGUFValueType.ARRAY and len(field.types) > 1 else None
        writer.add_key_value(key, field.contents(), vtype, sub_type=sub)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("merged")
    ap.add_argument("out")
    ap.add_argument("--base-ollama", default="qwen3:8b")
    ap.add_argument("--type", default="q8_0", choices=sorted(QTYPES))
    ap.add_argument("--name", default="plate-ai")
    args = ap.parse_args()

    merged = Path(args.merged)
    cfg = json.loads((merged / "config.json").read_text(encoding="utf-8"))
    n_blocks = int(cfg["num_hidden_layers"])
    reader = gguf.GGUFReader(stock_blob(args.base_ollama))
    stock_names = {t.name for t in reader.tensors}
    assert reader.fields["qwen3.block_count"].contents() == n_blocks, "base and merged model differ in depth"

    writer = gguf.GGUFWriter(args.out, arch="qwen3")
    writer.add_name(args.name)
    copy_metadata(reader, writer)
    writer.add_file_type(FILE_TYPES[args.type])
    writer.add_quantization_version(gguf.GGML_QUANT_VERSION)

    tmap = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN3, n_blocks)
    index = json.loads((merged / "model.safetensors.index.json").read_text(encoding="utf-8"))["weight_map"]
    files = sorted(set(index.values()))
    written = set()
    qtype = QTYPES[args.type]
    for fname in files:
        with safe_open(str(merged / fname), framework="pt") as fh:
            for hf_name in fh.keys():
                name = tmap.get_name(hf_name, try_suffixes=(".weight", ".bias"))
                if name is None:
                    raise SystemExit(f"no GGUF name for {hf_name}")
                data = fh.get_tensor(hf_name).to(torch.float32).numpy()
                if data.ndim == 1:
                    writer.add_tensor(name, data.astype(np.float32))
                elif qtype == gguf.GGMLQuantizationType.F16:
                    writer.add_tensor(name, data.astype(np.float16))
                else:
                    writer.add_tensor(name, quants.quantize(data, qtype), raw_dtype=qtype)
                written.add(name)
        print("  read", fname, flush=True)
    missing = stock_names - written
    extra = written - stock_names
    if missing or extra:
        raise SystemExit(f"tensor set differs from {args.base_ollama}: missing {sorted(missing)[:5]} extra {sorted(extra)[:5]}")
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file(progress=False)
    writer.close()
    print(f"wrote {args.out} ({Path(args.out).stat().st_size / 1e9:.1f} GB, {len(written)} tensors)")


if __name__ == "__main__":
    main()
