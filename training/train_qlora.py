"""QLoRA fine-tune of Qwen3-8B into plate-ai.

Why QLoRA and not full fine-tuning: full fine-tuning an 8B model needs ~130 GB of GPU memory
(weights + gradients + Adam states); this machine has one 24 GB RTX 4090. QLoRA keeps the base
frozen in 4-bit (~6 GB) and trains ~45M adapter weights (0.5% of the model). For a narrow job like
this one (JSON actions over a fixed tool list) it reaches the same accuracy, trains in about an hour,
and ships as a ~170 MB adapter on top of the stock qwen3:8b in Ollama.

Loss is only on the assistant JSON (the prompt is masked), so the model learns what to answer,
not to recite the system prompt.

Run with the training venv:
    training/.venv/Scripts/python.exe training/train_qlora.py --epochs 2
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    Trainer,
    TrainerCallback,
    TrainingArguments,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "training" / "data"
OUT = ROOT / "training" / "out"


def load_rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


class Collator:
    def __init__(self, pad_id: int):
        self.pad_id = pad_id

    def __call__(self, batch: list[dict]) -> dict[str, torch.Tensor]:
        n = max(len(b["input_ids"]) for b in batch)
        ids = torch.full((len(batch), n), self.pad_id, dtype=torch.long)
        labels = torch.full((len(batch), n), -100, dtype=torch.long)
        mask = torch.zeros((len(batch), n), dtype=torch.long)
        for i, b in enumerate(batch):
            k = len(b["input_ids"])
            ids[i, :k] = torch.tensor(b["input_ids"])
            labels[i, :k] = torch.tensor(b["labels"])
            mask[i, :k] = 1
        return {"input_ids": ids, "labels": labels, "attention_mask": mask}


class Progress(TrainerCallback):
    def __init__(self):
        self.t0 = time.time()

    def on_log(self, args, state, control, logs=None, **kw):
        if not logs:
            return
        done = state.global_step / max(1, state.max_steps)
        spent = time.time() - self.t0
        eta = spent / done - spent if done > 0 else 0
        keep = {k: round(v, 4) if isinstance(v, float) else v for k, v in logs.items()}
        print(f"step {state.global_step}/{state.max_steps}  {keep}  eta {eta / 60:.0f} min", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen3-8B")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--max-len", type=int, default=1536)
    ap.add_argument("--limit", type=int, default=0, help="train on the first N rows only (smoke test)")
    ap.add_argument("--out", default=str(OUT / "plate-ai-lora"))
    ap.add_argument("--init-adapter", default="", help="continue from an existing adapter instead of a fresh one")
    args = ap.parse_args()

    torch.backends.cuda.matmul.allow_tf32 = True
    tok = AutoTokenizer.from_pretrained(args.base)
    pad_id = tok.pad_token_id if tok.pad_token_id is not None else tok.convert_tokens_to_ids("<|endoftext|>")

    def encode(row: dict) -> dict:
        p = tok(row["prompt"], add_special_tokens=False)["input_ids"]
        c = tok(row["completion"], add_special_tokens=False)["input_ids"]
        ids = (p + c)[: args.max_len]
        labels = ([-100] * len(p) + c)[: args.max_len]
        return {"input_ids": ids, "labels": labels}

    train_rows = load_rows("train")
    eval_rows = load_rows("eval")
    if args.limit:
        train_rows = train_rows[: args.limit]
        eval_rows = eval_rows[: max(8, args.limit // 10)]
    cols = ["prompt", "completion"]
    train_ds = Dataset.from_list([{k: r[k] for k in cols} for r in train_rows]).map(encode, remove_columns=cols)
    eval_ds = Dataset.from_list([{k: r[k] for k in cols} for r in eval_rows]).map(encode, remove_columns=cols)
    lens = sorted(len(x) for x in train_ds["input_ids"])
    print(f"train {len(train_ds)} rows, eval {len(eval_ds)} rows; tokens per row median {lens[len(lens) // 2]}, max {lens[-1]}")
    sample = train_rows[0]
    check = tok(sample["completion"], add_special_tokens=False)["input_ids"]
    assert tok.decode(check).endswith("<|im_end|>"), "completion must end with <|im_end|> as a single special token"

    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.base, quantization_config=bnb, dtype=torch.bfloat16, device_map={"": 0}, attn_implementation="sdpa"
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora = LoraConfig(
        r=args.rank,
        lora_alpha=args.rank * 2,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    if args.init_adapter:
        # Round 2+: keep what the adapter already knows and add the new data on top.
        model = PeftModel.from_pretrained(model, args.init_adapter, is_trainable=True)
        print("continuing from", args.init_adapter)
    else:
        model = get_peft_model(model, lora)
    model.print_trainable_parameters()

    steps_per_epoch = math.ceil(len(train_ds) / (args.batch * args.accum))
    targs = TrainingArguments(
        output_dir=str(OUT / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_steps=max(5, int(0.03 * steps_per_epoch * args.epochs)),
        weight_decay=0.0,
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=max(20, steps_per_epoch // 2),
        save_strategy="steps",
        save_steps=max(50, steps_per_epoch // 2),
        save_total_limit=2,
        bf16=True,
        optim="paged_adamw_8bit",
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        dataloader_num_workers=0,
        report_to=[],
        remove_unused_columns=False,
        disable_tqdm=True,
        prediction_loss_only=True,
    )
    class CompletionLossTrainer(Trainer):
        """Same loss as the model's own, computed only where it counts.

        Labels are -100 on the ~600-token prompt, so logits there are thrown away. Building them anyway costs
        B x L x 152k floats (several GB at batch 4), which on a 24 GB card spills into system memory and
        crawls. Here the head runs only on the answer positions, with the same shift and normalisation.
        """

        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.model_accepts_loss_kwargs = False  # a plain per-micro-batch mean; Trainer averages over accumulation

        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            labels = inputs["labels"]
            base = model.get_base_model() if hasattr(model, "get_base_model") else model
            hidden = base.model(input_ids=inputs["input_ids"], attention_mask=inputs.get("attention_mask")).last_hidden_state
            targets = labels[:, 1:]
            keep = targets != -100
            picked = hidden[:, :-1][keep]
            logits = base.lm_head(picked).float()
            loss = torch.nn.functional.cross_entropy(logits, targets[keep])
            return (loss, {"loss": loss}) if return_outputs else loss

    trainer = CompletionLossTrainer(
        model=model,
        args=targs,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        data_collator=Collator(pad_id),
        callbacks=[Progress()],
    )
    resume = os.environ.get("RESUME") or None
    trainer.train(resume_from_checkpoint=resume)
    metrics = trainer.evaluate()
    print("final eval", metrics)
    Path(args.out).mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    (Path(args.out) / "train_meta.json").write_text(
        json.dumps({"base": args.base, "epochs": args.epochs, "lr": args.lr, "rank": args.rank, "rows": len(train_ds), "eval": metrics}, indent=2),
        encoding="utf-8",
    )
    print("saved adapter to", args.out)


if __name__ == "__main__":
    main()
