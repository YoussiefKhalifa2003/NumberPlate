"""Turn the trained adapter into the Ollama model `plate-ai`.

Ollama 0.40 refuses LoRA adapters (`ADAPTER`), imports safetensors only through MLX (absent on
Windows), and does not quantize GGUF at import. So:

1. Merge: Qwen3-8B (bf16, on CPU) + the adapter -> training/out/<name>-merged (safetensors).
2. GGUF: training/to_gguf.py writes it as Q8_0 (~8.7 GB, near lossless) with all metadata copied
   from the stock qwen3:8b GGUF (same architecture and tokenizer).
3. Import: `ollama create <name>` with qwen3's own chat template, so think=false, tool calls and stop
   tokens behave exactly as with the stock qwen3:8b.

The desk picks it up with ASSISTANT_LLM=ollama (ASSISTANT_MODEL defaults to plate-ai).

    training/.venv/Scripts/python.exe training/export_ollama.py                    # final adapter
    training/.venv/Scripts/python.exe training/export_ollama.py --adapter training/out/ckpt-307 --name plate-ai-e1
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "training" / "out"

PARAMS = """PARAMETER temperature 0.1
PARAMETER top_k 20
PARAMETER top_p 0.9
PARAMETER repeat_penalty 1
PARAMETER num_ctx 8192
PARAMETER num_predict 400
PARAMETER stop <|im_start|>
PARAMETER stop <|im_end|>
"""


def merge(base: str, adapter: Path, dest: Path) -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    print("loading base on CPU (bf16)…", flush=True)
    model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.bfloat16, device_map="cpu", low_cpu_mem_usage=True)
    model = PeftModel.from_pretrained(model, str(adapter))
    print("merging…", flush=True)
    model = model.merge_and_unload()
    dest.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(dest), safe_serialization=True, max_shard_size="5GB")
    AutoTokenizer.from_pretrained(base).save_pretrained(str(dest))
    print("merged ->", dest, flush=True)


def qwen3_template(base_ollama: str) -> str:
    return subprocess.run(["ollama", "show", base_ollama, "--template"], check=True, capture_output=True, text=True, encoding="utf-8").stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default=str(OUT / "plate-ai-lora"))
    ap.add_argument("--base-hf", default="Qwen/Qwen3-8B")
    ap.add_argument("--base-ollama", default="qwen3:8b", help="metadata and chat template are copied from it")
    ap.add_argument("--name", default="plate-ai")
    ap.add_argument("--type", default="q8_0", choices=["q8_0", "q4_0", "f16"])
    ap.add_argument("--keep", action="store_true", help="keep the merged folder and the GGUF")
    args = ap.parse_args()

    merged = OUT / f"{args.name}-merged"
    gguf_path = OUT / f"{args.name}-{args.type}.gguf"
    if not (merged / "config.json").exists():
        merge(args.base_hf, Path(args.adapter), merged)
    if not gguf_path.exists():
        subprocess.run(
            [sys.executable, "-I", str(ROOT / "training" / "to_gguf.py"), str(merged), str(gguf_path),
             "--base-ollama", args.base_ollama, "--type", args.type, "--name", args.name],
            check=True,
        )
    template = qwen3_template(args.base_ollama).strip("\n")
    modelfile = OUT / f"Modelfile.{args.name}"
    modelfile.write_text(f'FROM {gguf_path.as_posix()}\nTEMPLATE """{template}"""\n{PARAMS}', encoding="utf-8")
    subprocess.run(["ollama", "create", args.name, "-f", str(modelfile)], check=True)
    print(f"created Ollama model {args.name}", flush=True)
    if not args.keep:
        # Ollama copied the weights into its own store; the working copies are ~25 GB.
        gguf_path.unlink(missing_ok=True)
        shutil.rmtree(merged, ignore_errors=True)


if __name__ == "__main__":
    main()
