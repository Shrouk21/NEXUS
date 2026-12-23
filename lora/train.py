"""Fine-tune a small open model to read bids, with LoRA. Needs a GPU, such as a free Kaggle T4.

    python lora/train.py                       about 20 to 40 minutes on a T4
    python lora/train.py --limit 8 --epochs 1  quick check that everything works

LoRA leaves the model as it is and trains a small set of extra numbers beside it. The result,
the adapter, is only a few tens of megabytes. It is saved in lora/adapter.
"""
import argparse
import json
import random
from pathlib import Path
from time import perf_counter

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

from make_data import messages

HERE = Path(__file__).resolve().parent
BASE = "Qwen/Qwen2.5-1.5B-Instruct"    # Apache 2.0
SEED = 2026


def rows(split):
    return [json.loads(line) for line in (HERE / f"data/{split}.jsonl").read_text(encoding="utf-8").splitlines()]


def encode(row, tokenizer):
    """Token ids and labels. The model is only trained on the answer, not on the question."""
    question = tokenizer.apply_chat_template(messages(row), tokenize=False, add_generation_prompt=True)
    answer = json.dumps(row["answer"], ensure_ascii=False) + tokenizer.eos_token
    q = tokenizer(question, add_special_tokens=False)["input_ids"]
    a = tokenizer(answer, add_special_tokens=False)["input_ids"]
    return torch.tensor([q + a]), torch.tensor([[-100] * len(q) + a])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=BASE)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--rate", type=float, default=2e-4)
    parser.add_argument("--accumulate", type=int, default=4, help="bids per training step")
    parser.add_argument("--limit", type=int, help="use only this many bids")
    parser.add_argument("--out", type=Path, default=HERE / "adapter")
    args = parser.parse_args()

    torch.manual_seed(SEED)
    rng = random.Random(SEED)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        print("No GPU found. In Kaggle choose Settings, Accelerator, GPU T4. This will be very slow.", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.float32).to(device)
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs=dict(use_reentrant=False))
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    trained = [p for p in model.parameters() if p.requires_grad]
    size = sum(p.numel() for p in trained)
    print(f"Training {size:,} of {sum(p.numel() for p in model.parameters()):,} numbers on {device}", flush=True)

    train = [encode(r, tokenizer) for r in rows("train")[:args.limit]]
    val = [encode(r, tokenizer) for r in rows("val")[:args.limit]]
    print(f"{len(train)} training bids, longest {max(x.shape[1] for x, _ in train)} tokens", flush=True)
    steps = args.epochs * -(-len(train) // args.accumulate)
    optimizer = torch.optim.AdamW(trained, lr=args.rate, weight_decay=0.01)
    warm = max(1, steps // 20)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: min((s + 1) / warm, max(0.0, (steps - s) / max(1, steps - warm))))
    # T4 cards compute fastest in 16-bit numbers. The scaler keeps very small gradients from vanishing.
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")

    def loss_of(pair):
        with torch.autocast(device, dtype=torch.float16, enabled=device == "cuda"):
            return model(input_ids=pair[0].to(device), labels=pair[1].to(device)).loss

    def validate():
        model.eval()
        with torch.no_grad():
            value = sum(loss_of(p).item() for p in val) / len(val)
        model.train()
        return value

    start, best, history = perf_counter(), None, []
    print(f"Before training: validation loss {validate():.4f}", flush=True)
    for epoch in range(1, args.epochs + 1):
        rng.shuffle(train)
        total = 0.0
        for first in range(0, len(train), args.accumulate):
            group = train[first:first + args.accumulate]
            for pair in group:
                loss = loss_of(pair)
                total += loss.item()
                scaler.scale(loss / len(group)).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(trained, 1.0)
            scaler.step(optimizer)
            scaler.update()
            schedule.step()
            optimizer.zero_grad(set_to_none=True)
            if first // args.accumulate % 10 == 0:
                print(f"  epoch {epoch}, bid {first + len(group)}/{len(train)}, {(perf_counter() - start) / 60:.1f} min", flush=True)
        row = dict(epoch=epoch, train_loss=total / len(train), val_loss=validate())
        history.append(row)
        print(f"Epoch {epoch}: training loss {row['train_loss']:.4f}, validation loss {row['val_loss']:.4f}", flush=True)
        if best is None or row["val_loss"] < best:     # keep the version that does best on unseen bids
            best = row["val_loss"]
            model.save_pretrained(args.out)
            tokenizer.save_pretrained(args.out)
    log = dict(base=args.model, trained_numbers=size, bids=len(train), epochs=args.epochs, rank=args.rank, rate=args.rate,
               minutes=round((perf_counter() - start) / 60, 1), best_val_loss=best, history=history,
               gpu=torch.cuda.get_device_name() if device == "cuda" else None)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results/training.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    print(f"Saved the best adapter in {args.out}")


if __name__ == "__main__":
    main()
