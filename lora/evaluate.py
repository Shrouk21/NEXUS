"""Compare bid readers on 40 held-out bids: small model before and after tuning, big model, router.

    python lora/evaluate.py base       small model before tuning (GPU)
    python lora/evaluate.py tuned      small model with the adapter (GPU)
    python lora/evaluate.py served     the tuned model through the vLLM server
    python lora/evaluate.py big        gpt-oss-120b through Groq, 40 requests, remembered
    python lora/evaluate.py score      the table for everything that has been run

Each reader gets the same prompt and one try. Python then applies the same checks and rules as
in NEXUS. "Router" uses the tuned model's answer if it passes the checks, else the big model's.
"""
import json
from pathlib import Path
import sys
from time import perf_counter

from make_data import messages
import nexus_request  # remembers model answers, so a second run is free
from nexus import models

ai = nexus_request.ai
HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
READERS = ("base", "tuned", "served", "big")


def test_rows():
    return [json.loads(line) for line in (HERE / "data/test.jsonl").read_text(encoding="utf-8").splitlines()]


def save(reader, replies):
    RESULTS.mkdir(exist_ok=True)
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in replies)
    (RESULTS / f"{reader}.jsonl").write_text(text, encoding="utf-8")
    print(f"Saved {len(replies)} answers of the reader '{reader}'")


def on_gpu(reader, batch=8):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from train import BASE
    adapter = HERE / "adapter"
    name = json.loads((adapter / "adapter_config.json").read_text())["base_model_name_or_path"] if adapter.exists() else BASE
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(name, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(name, dtype=torch.float16 if device == "cuda" else torch.float32).to(device)
    if reader == "tuned":
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
    model.eval()
    replies, rows = [], test_rows()
    for first in range(0, len(rows), batch):
        group = rows[first:first + batch]
        texts = [tokenizer.apply_chat_template(messages(r), tokenize=False, add_generation_prompt=True) for r in group]
        inputs = tokenizer(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(device)
        start = perf_counter()
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=1200, do_sample=False,
                                 pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id)
        seconds = (perf_counter() - start) / len(group)
        for row, asked, ids in zip(group, inputs["attention_mask"].sum(1).tolist(), out[:, inputs["input_ids"].shape[1]:]):
            answer = tokenizer.decode(ids, skip_special_tokens=True)
            replies.append(dict(id=row["id"], answer=answer, seconds=round(seconds, 3), usd=0,
                                tokens_in=asked, tokens_out=len(tokenizer(answer)["input_ids"])))
        print(f"  {len(replies)}/{len(rows)}", flush=True)
    save(reader, replies)


def by_request(reader):
    route, replies = "small" if reader == "served" else "main", []
    for row in test_rows():
        try:
            reply = ai.send(messages(row), ai.Bid, route)
        except ai.ModelError as error:
            reply = dict(choices=[dict(message=dict(content=str(error)))], usage={}, seconds=0)
        except ai.Unavailable as reason:
            print(f"PAUSED after {len(replies)} bids: {reason}\nRun the same command later. Finished answers cost nothing again.")
            return
        used = reply.get("usage", {})
        tokens_in, tokens_out = used.get("prompt_tokens", 0), used.get("completion_tokens", 0)
        replies.append(dict(id=row["id"], answer=reply["choices"][0]["message"].get("content") or "", seconds=round(reply["seconds"], 3),
                            tokens_in=tokens_in, tokens_out=tokens_out, usd=models.cost(models.name_of(route), tokens_in, tokens_out)))
        print(f"  {len(replies)}/40", flush=True)
    save(reader, replies)


def parse(text):
    """The answer, or None if it does not have the right shape. Text around the JSON is allowed."""
    try:
        return ai.Bid.model_validate_json(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:      # also covers a ValidationError and a missing bracket
        return None


def grade(row, reply):
    needed = [dict(rule="equals", disputed=False) | r for r in row["requirements"]]
    truth = ai.Bid.model_validate(row["answer"])
    want = ai.decide(truth, needed, row["bid"])
    answer = parse(reply["answer"])
    if answer is None:
        return dict(shape=False, clean=False, findings=0, total=len(needed), price=False, status=False, false_approval=False)
    got, given = ai.decide(answer, needed, row["bid"]), {f.id: f for f in answer.findings}
    right = 0
    for r, gold in zip(needed, truth.findings, strict=True):
        f = given.get(r["id"])
        if f is None or f.evidence != gold.evidence:
            continue
        if gold.evidence == "stated" and r["kind"] == "text":
            right += f.text_match == gold.text_match
        elif gold.evidence == "stated":
            try:
                right += ai.typed(f.offered or "", r["kind"]) == ai.typed(gold.offered, r["kind"])
            except ValueError:
                pass
        else:
            right += 1
    # The manipulation flag comes from Python and is the same for every reader.
    return dict(shape=True, clean=not ai.bid_problems(answer, needed, row["bid"]), findings=right, total=len(needed),
                price=(answer.price.total, answer.price.vat) == (truth.price.total, truth.price.vat)
                and got["total_gbp_without_vat"] == want["total_gbp_without_vat"],
                status=got["status"] == want["status"],
                false_approval=got["status"] == "eligible" != want["status"])


def score():
    rows, answers = test_rows(), {}
    for reader in READERS:
        path = RESULTS / f"{reader}.jsonl"
        if path.exists():
            answers[reader] = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if not answers:
        raise SystemExit("Nothing to score yet. Run a reader first.")
    small = answers.get("served") or answers.get("tuned")
    if small and "big" in answers:
        # The router: what the small model spent, plus the big model where a check failed.
        routed, kept = [], 0
        for row, s, b in zip(rows, small, answers["big"], strict=True):
            if grade(row, s)["clean"]:
                routed.append(s)
                kept += 1
            else:
                routed.append(dict(b, seconds=s["seconds"] + b["seconds"], tokens_in=s["tokens_in"] + b["tokens_in"],
                                   tokens_out=s["tokens_out"] + b["tokens_out"]))
        answers["router"] = routed
    lines = ["NEXUS | BID READERS | 40 held-out fictional bids, one try each",
             "Products and sentences of these bids never appear in the training data.",
             f"{'Reader':<9}{'Right shape':>12}{'Passes checks':>15}{'Facts right':>13}{'Price right':>13}"
             f"{'Decision right':>16}{'False approvals':>17}{'s/bid':>8}{'$/1000 bids':>13}"]
    table = {}
    for reader, replies in answers.items():
        g = [grade(r, a) for r, a in zip(rows, replies, strict=True)]
        n, facts = len(g), sum(x["total"] for x in g)
        t = table[reader] = dict(shape=sum(x["shape"] for x in g), clean=sum(x["clean"] for x in g),
                                 facts=sum(x["findings"] for x in g) / facts, price=sum(x["price"] for x in g),
                                 status=sum(x["status"] for x in g), false_approvals=sum(x["false_approval"] for x in g),
                                 seconds=sum(a["seconds"] for a in replies) / n, usd=1000 * sum(a["usd"] for a in replies) / n)
        shape, clean, price, status = (f"{t[k]}/{n}" for k in ("shape", "clean", "price", "status"))
        lines.append(f"{reader:<9}{shape:>12}{clean:>15}{t['facts']:>13.1%}{price:>13}{status:>16}{t['false_approvals']:>17}"
                     f"{t['seconds']:>8.2f}{t['usd']:>13.2f}")
    if "router" in answers:
        lines.append(f"The router kept {kept}/40 answers of the small model and asked the big model for {40 - kept}.")
    lines.append("The small model's price is 0 because the GPU is free here. A rented GPU costs money per hour.")
    print("\n".join(lines))
    (RESULTS / "scores.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (RESULTS / "scores.json").write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")


def main():
    choice = sys.argv[1] if len(sys.argv) == 2 else ""
    if choice in ("base", "tuned"):
        on_gpu(choice)
    elif choice in ("served", "big"):
        by_request(choice)
    elif choice == "score":
        score()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
