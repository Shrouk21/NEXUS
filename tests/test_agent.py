"""Agent tests with scripted model answers. They need no model download and no key."""
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import nexus_agent as agent
from nexus import rag
from tests.test_rag import FakeEmbedder, PASSAGES

LIBRARY = {"T-1": dict(title="Laptops", text="Tender text", bids={"ash": "Ash bid", "oak": "Oak bid"})}


def check(name, label, reason, *quotes):
    return dict(id="R1", name=name, label=label, reason=reason, offered=None, quotes=list(quotes))


REVIEW = dict(requirements=[], dropped=[], warnings=[], shortlist=["ash"], bids={
    "ash": dict(status="eligible", total_gbp_without_vat=Decimal("1200.00"), price_reason="consistent",
                checks=[check("ram_gb", "PASS", "32 against at least 32", "32 GB")]),
    "oak": dict(status="review", total_gbp_without_vat=None, price_reason="price incomplete",
                checks=[check("warranty", "REVIEW", "not stated in the bid", "<b>bold</b> | [x](http://evil)")])})


def call(name, **arguments):
    return dict(name=name, arguments=json.dumps(arguments))


def final(status="answered", message=None, *statements):
    return call("give_answer", status=status, message=message, statements=[
        dict(text=t, citations=[dict(passage=p, quote=q)]) for t, p, q in statements])


GOOD = final("answered", None, ("Ash costs £1,200.00.", "review T-1 ash", "Price £1,200.00 without VAT"))
REVIEW_CALL = call("review_bids", tender="T-1", bids=["ash", "oak"])


class AgentTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.sent, self.previews = Path(folder.name), [], []

    def run_agent(self, *script, approve=False, request="Compare the bids"):
        """script holds one entry per model call: a tool call, a list of them, a string or an exception."""
        def post(body):
            self.sent.append(json.loads(json.dumps(body)))
            entry = script[min(len(self.sent), len(script)) - 1]
            if isinstance(entry, BaseException):
                raise entry
            message = dict(content=entry) if isinstance(entry, str) else dict(content=None, tool_calls=[
                dict(id=f"c{i}", type="function", function=c) for i, c in enumerate(entry if isinstance(entry, list) else [entry])])
            return dict(choices=[dict(message=message)], usage=dict(prompt_tokens=1000, completion_tokens=100), seconds=1.0)

        def ask_user(description, preview):
            self.previews.append(preview)
            return approve
        with (patch.object(agent.ai, "post", post), patch.object(agent.ai, "review", lambda *a: REVIEW),
              patch.object(agent.nexus_request, "remembered", lambda question, make: make()),
              patch.object(agent, "LOGS", self.folder / "logs"), patch.object(agent, "OUTPUTS", self.folder / "out")):
            return agent.handle(request, LIBRARY, rag.Index(PASSAGES, FakeEmbedder()), ask_user)

    def saved(self):
        return list(self.folder.glob("out/*"))

    def test_question_with_search(self):
        result = self.run_agent(call("search_notices", query="notebook"),
                                final("answered", None, ("25 laptops are needed.", "A#1", "We need 25 laptops")))
        self.assertEqual((result["status"], result["totals"]["calls"], result["totals"]["tokens"]), ("answered", 2, 2200))
        log = json.loads(next(self.folder.glob("logs/*.json")).read_text(encoding="utf-8"))
        self.assertEqual([s["tool"] for s in log["steps"]], ["search_notices", "give_answer"])

    def test_nothing_is_saved_without_yes(self):
        for approve in (False, None, "no", 1):
            self.sent = []
            result = self.run_agent(REVIEW_CALL, call("save_report", tender="T-1"), GOOD, approve=approve)
            self.assertEqual((result["status"], result["files"], self.saved()), ("answered", [], []))

    def test_no_means_no(self):
        self.run_agent(REVIEW_CALL, call("save_report", tender="T-1"), call("save_report", tender="T-1"), GOOD)
        self.assertEqual(len(self.previews), 1)

    def test_approved_report(self):
        result = self.run_agent(REVIEW_CALL, call("save_report", tender="T-1"), GOOD, approve=True)
        text = self.saved()[0].read_text(encoding="utf-8")
        self.assertEqual((result["files"], text), ([str(self.saved()[0])], self.previews[0]))
        self.assertIn("| ash | eligible | £1,200.00 |", text)
        self.assertIn("- warranty: not stated in the bid", text)
        self.assertNotIn("<b>", text)
        self.assertNotIn("[x](", text)

    def test_report_needs_a_review(self):
        result = self.run_agent(call("save_report", tender="../../etc"), REVIEW_CALL, GOOD, approve=True)
        self.assertIn("review the bids", result["steps"][0]["error"])
        self.assertEqual(self.saved(), [])

    def test_wrong_calls_are_sent_back(self):
        result = self.run_agent(call("delete_everything"), dict(name="review_bids", arguments="{broken"),
                                call("review_bids", tender="T-9", bids=["ash"]), call("review_bids", tender="T-1", bids=["zebra"]),
                                "plain text", REVIEW_CALL, GOOD)
        self.assertEqual(result["status"], "answered")
        self.assertEqual([bool(s["error"]) for s in result["steps"]], [True] * 5 + [False] * 2)
        self.assertIn("unknown tool", self.sent[1]["messages"][-1]["content"])

    def test_rejected_request_is_retried(self):
        self.assertEqual(self.run_agent(agent.ai.ModelError("400"), REVIEW_CALL, GOOD)["status"], "answered")

    def test_invented_answers_never_reach_the_user(self):
        wrong = final("answered", None, ("Ash costs £900.", "review T-1 ash", "Price £900 without VAT"))
        result = self.run_agent(REVIEW_CALL, wrong)
        self.assertEqual((result["status"], result["statements"], len(self.sent)), ("failed", [], agent.STEPS))
        self.sent = []
        result = self.run_agent(REVIEW_CALL, final("needs a human", "Pay £777 now."), final("needs a human", "A buyer must award."))
        self.assertIn("777", result["steps"][1]["error"])
        self.assertEqual(result["message"], "A buyer must award.")

    def test_last_step_must_answer(self):
        self.run_agent(call("list_tenders"))
        self.assertEqual(self.sent[-1]["tool_choice"]["function"]["name"], "give_answer")

    def test_service_down(self):
        result = self.run_agent(REVIEW_CALL, agent.ai.Unavailable("Groq limit reached. Try again in 14 minutes."))
        self.assertEqual((result["status"], result["message"]), ("failed", "Groq limit reached. Try again in 14 minutes."))


if __name__ == "__main__":
    unittest.main()
