"""Fine-tuning data and scoring tests. They need no GPU and no key."""
import json
import random
import sys
import unittest

import ai_review as ai

sys.path.insert(0, str(ai.ROOT / "lora"))
import evaluate  # noqa: E402
import make_data  # noqa: E402

ROWS = {s: [json.loads(line) for line in (make_data.OUT / f"{s}.jsonl").read_text(encoding="utf-8").splitlines()]
        for s in make_data.SIZES}


def reply(answer):
    return dict(answer=answer if isinstance(answer, str) else json.dumps(answer))


class LoraTests(unittest.TestCase):
    def test_every_answer_passes_the_rules(self):
        for split, rows in ROWS.items():
            self.assertEqual(len(rows), make_data.SIZES[split])
            for row in rows:
                make_data.check(row)
                self.assertEqual(ai.bid_problems(ai.Bid.model_validate(row["answer"]), row["requirements"], row["bid"]), [])

    def test_test_set_is_separate(self):
        seen = {r["product"] for s in ("train", "val") for r in ROWS[s]}
        self.assertEqual(seen & {r["product"] for r in ROWS["test"]}, set())
        for say in make_data.SAY.values():
            self.assertEqual(set(say["train"]) & set(say["test"]), set())

    def test_same_seed_gives_same_data(self):
        rng = random.Random(make_data.SEED)
        self.assertEqual(json.loads(json.dumps(make_data.make(rng, "train")))["bid"], ROWS["train"][0]["bid"])

    def test_perfect_and_broken_answers(self):
        for row in ROWS["test"]:
            g = evaluate.grade(row, reply("Here it is:\n" + json.dumps(row["answer"])))
            self.assertTrue(g["clean"] and g["price"] and g["status"] and g["findings"] == g["total"], row["id"])
            self.assertEqual(evaluate.grade(row, reply("no idea"))["findings"], 0)

    def test_wrong_value_is_noticed(self):
        row = ROWS["test"][0]
        answer = json.loads(json.dumps(row["answer"]))
        answer["findings"][0]["offered"] = "99999"
        g = evaluate.grade(row, reply(answer))
        self.assertEqual((g["clean"], g["findings"]), (False, g["total"] - 1))


if __name__ == "__main__":
    unittest.main()
