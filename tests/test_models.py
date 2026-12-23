"""Model call tests against a small local server, so the real LiteLLM code runs. No key, no internet."""
import http.server
import json
import os
import threading
import unittest
from unittest.mock import patch

import ai_review as ai
from nexus import models


class Server(http.server.BaseHTTPRequestHandler):
    script, seen = [], []

    def do_POST(self):
        self.seen.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        status, headers, answer = self.script.pop(0)
        data = json.dumps(answer if status == 200 else dict(error=dict(message="problem", type="x"))).encode()
        self.send_response(status)
        for k, v in {**headers, "Content-Type": "application/json", "Content-Length": len(data)}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def ok(content):
    return 200, {}, dict(id="x", object="chat.completion", created=1, model="m", choices=[
        dict(index=0, finish_reason="stop", message=dict(role="assistant", content=content))],
        usage=dict(prompt_tokens=1000, completion_tokens=100, total_tokens=1100))


BODY = dict(messages=[dict(role="user", content="hi")])


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Server.script, Server.seen, self.waited = [], [], []
        for change in (patch.dict(os.environ, GROQ_API_KEY="test", GROQ_API_BASE=self.url), patch("builtins.print"),
                       patch.multiple(models, SMALL="hosted_vllm/reader", SMALL_URL=self.url, FALLBACK=None, sleep=self.waited.append)):
            change.start()
            self.addCleanup(change.stop)

    def test_request_and_reply(self):
        Server.script[:] = [ok("hello")]
        reply = models.call(BODY)
        self.assertEqual((reply["choices"][0]["message"]["content"], reply["model"], reply["usage"]["prompt_tokens"]),
                         ("hello", models.MAIN, 1000))
        self.assertEqual(Server.seen[0][1]["model"], "openai/gpt-oss-120b")
        self.assertEqual(round(models.cost(models.MAIN, 1000, 100), 6), 0.000401)

    def test_short_limit_waits_and_long_limit_stops(self):
        Server.script[:] = [(429, {"retry-after": 7}, None), ok("hello")]
        models.call(BODY)
        self.assertEqual((self.waited, len(Server.seen)), ([8.0], 2))
        Server.script[:] = [(429, {"retry-after": 900}, None)]
        with self.assertRaisesRegex(models.Unavailable, "15 minutes"):
            models.call(BODY)
        self.assertEqual(len(Server.seen), 3)      # no hidden retries

    def test_rejected_request(self):
        Server.script[:] = [(400, {}, None)]
        with self.assertRaises(models.ModelError):
            models.call(BODY)

    def test_fallback(self):
        Server.script[:] = [(429, {"retry-after": 900}, None), ok("from the other model")]
        with patch.object(models, "FALLBACK", "groq/openai/gpt-oss-20b"):
            self.assertEqual(models.call(BODY)["model"], "groq/openai/gpt-oss-20b")

    def test_missing_key(self):
        with patch.dict(os.environ, GROQ_API_KEY=""), self.assertRaisesRegex(models.Unavailable, "GROQ_API_KEY"):
            models.call(BODY)

    def route(self, *script):
        """Read one bid with the router on. Returns the status and the models that were asked."""
        Server.script[:] = script
        needed = [dict(id="R1", name="ram_gb", kind="number", rule="at least", value="32", disputed=False)]
        with patch.object(ai, "send", ai.send), patch.dict(ai.OPTIONS, router=True, verifier=False):
            import nexus_request
            with patch.object(ai, "send", nexus_request.original_send):
                bid = ai.read_bid("t", "We offer 32 GB. Total £5 excluding VAT.", needed, [])
        return bid["status"], [body["model"] for _, body in Server.seen]

    def reading(self, quote="We offer 32 GB"):
        return ok(json.dumps(dict(findings=[dict(id="R1", evidence="stated", offered="32", text_match="not text", quotes=[quote])],
                                  price=dict(lines=[dict(quantity=1, unit_price=5)], total=5, vat="excluded",
                                             quote="Total £5 excluding VAT"))))

    def test_router_keeps_a_good_small_answer(self):
        self.assertEqual(self.route(self.reading()), ("eligible", ["reader"]))

    def test_router_asks_the_big_model_when_a_check_fails(self):
        for bad in (self.reading("an invented quote"), ok("not json"), (500, {}, None), (400, {}, None)):
            Server.seen.clear()
            self.assertEqual(self.route(bad, self.reading()), ("eligible", ["reader", "openai/gpt-oss-120b"]))


if __name__ == "__main__":
    unittest.main()
