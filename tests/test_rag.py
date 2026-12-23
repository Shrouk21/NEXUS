"""Search and citation tests. They need no model download and no key."""
import json
import unittest
from unittest.mock import patch

import numpy as np

import nexus_ask
from nexus import rag


class FakeEmbedder:
    """Knows that 'notebook' and 'laptop' mean the same."""
    def compute(self, texts):
        rows = np.array([[1.0 * any(w in t.lower() for w in ("laptop", "notebook")), 0.1] for t in texts])
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)
    documents = compute


PASSAGES = [rag.Passage("A#1", "A", 1, "", "We need 25 laptops by 27 March 2026.", ""),
            rag.Passage("B#1", "B", 1, "", "Catering for 1,200 guests.", ""),
            rag.Passage("C#1", "C", 1, "", "Road repairs in the city.", "")]


def reply(status, *statements):
    return json.dumps(dict(status=status, missing=None, statements=[
        dict(text=t, citations=[dict(passage=p, quote=q)]) for t, p, q in statements]))


class RagTests(unittest.TestCase):
    def test_chunks_keep_all_words(self):
        text = "Title\nScope\n" + "\n".join(f"line {i} with a few words" for i in range(200)) + "\n" + "long " * 500
        for name, cut in rag.CHUNKING.items():
            passages = cut("doc", [text, ""])
            self.assertEqual(len({p.id for p in passages}), len(passages))
            self.assertTrue(all(len(p.text.split()) <= rag.WORDS for p in passages), name)
            self.assertLessEqual(set(text.split()), {w for p in passages for w in p.text.split()})
        self.assertEqual(rag.windows("empty", [""]) + rag.structured("empty", ["", "{ }"]), [])

    def test_dense_and_hybrid_find_synonyms(self):
        index = rag.Index(PASSAGES, FakeEmbedder())
        self.assertEqual(index.find("notebook", 1, "dense")[0].id, "A#1")
        self.assertEqual(index.find("notebook", 1)[0].id, "A#1")
        self.assertEqual(index.find("guests", 1, "bm25")[0].id, "B#1")
        with self.assertRaises(ValueError):
            index.rank("x", "magic")

    def test_citation_check(self):
        check = lambda text, *c: rag.citation_problems(text, list(c), PASSAGES)
        self.assertEqual(check("25 laptops are needed.", ("A#1", "25  laptops")), [])
        self.assertEqual(check("There are 1200 guests.", ("B#1", "1,200 guests")), [])
        self.assertTrue(check("No proof."))
        self.assertTrue(check("Laptops.", ("Z#9", "25 laptops")))
        self.assertTrue(check("Laptops.", ("A#1", "30 laptops")))
        self.assertTrue(check("30 laptops are needed.", ("A#1", "25 laptops")))
        self.assertTrue(check("Laptops.", ("A#1", " ")))

    def ask(self, *replies):
        self.sent = []

        def send(messages, model_class, route="main"):
            self.sent.append(messages)
            return dict(choices=[dict(message=dict(content=replies[min(len(self.sent), len(replies)) - 1]))],
                        usage={}, seconds=0)
        with patch.object(nexus_ask.ai, "send", send), patch("builtins.print"):
            return nexus_ask.answer("How many laptops?", rag.Index(PASSAGES, FakeEmbedder()))

    def test_answer_with_source(self):
        result = self.ask(reply("answered", ("25 laptops are needed.", "A#1", "We need 25 laptops")))
        self.assertEqual((result["status"], result["statements"][0]["citations"][0]["source"]), ("answered", "A"))

    def test_invented_quote_is_repaired(self):
        result = self.ask(reply("answered", ("40 laptops.", "A#1", "We need 40 laptops")),
                          reply("answered", ("25 laptops.", "A#1", "We need 25 laptops")))
        self.assertEqual((result["status"], len(self.sent)), ("answered", 2))

    def test_unproven_statement_is_removed(self):
        result = self.ask(reply("answered", ("25 laptops.", "A#1", "25 laptops"), ("Delivery is free.", "A#1", "free delivery")))
        self.assertEqual((result["status"], len(result["statements"]), result["removed"]),
                         ("partly", 1, ["Delivery is free."]))
        result = self.ask(reply("answered", ("Delivery is free.", "A#1", "free delivery")))
        self.assertEqual((result["status"], result["statements"]), ("not found", []))

    def test_not_found_and_broken_answers(self):
        self.assertEqual(self.ask(reply("not found"))["status"], "not found")
        self.assertEqual(self.ask("{broken")["status"], "failed")


if __name__ == "__main__":
    unittest.main()
