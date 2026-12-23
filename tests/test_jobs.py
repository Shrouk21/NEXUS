"""The demo's approval step and uploads. No model and no key."""
import time
import unittest

from nexus import jobs, upload


def wait_for(condition):
    end = time.time() + 5
    while not condition():
        if time.time() > end:
            raise AssertionError("took too long")
        time.sleep(0.01)


def asks(request, library, index, approve):
    return approve("Save?", "text")


class JobTests(unittest.TestCase):
    def job(self, handle, **options):
        return jobs.Job(handle, "r", {}, None, **options).start()

    def test_agent_waits_for_the_button(self):
        for choice in (True, False):
            job = self.job(asks)
            wait_for(lambda: job.question)
            self.assertEqual((job.state, job.question["preview"]), ("working", "text"))
            job.decide(choice)
            wait_for(lambda: job.state == "done")
            self.assertIs(job.result, choice)

    def test_no_answer_means_no(self):
        job = self.job(asks, patience=0.05)
        wait_for(lambda: job.state == "done")
        self.assertIs(job.result, False)

    def test_early_click_approves_nothing(self):
        job = jobs.Job(asks, "r", {}, None, patience=0.05)
        job.decide(True)
        job.start()
        wait_for(lambda: job.state == "done")
        self.assertIs(job.result, False)

    def test_one_at_a_time(self):
        first, second = self.job(asks), None
        wait_for(lambda: first.question)
        second = self.job(asks)
        time.sleep(0.05)
        self.assertEqual((second.state, second.question), ("waiting", None))
        first.decide(True)
        wait_for(lambda: second.question)
        second.decide(False)
        wait_for(lambda: second.state == "done")

    def test_a_crash_is_reported_and_frees_the_turn(self):
        def crash(*_):
            raise SystemExit("limit")
        job = self.job(crash)
        wait_for(lambda: job.state == "done")
        self.assertIn("limit", job.error)
        self.assertFalse(jobs.TURN.locked())


class UploadTests(unittest.TestCase):
    TEXT = b"We need ten laptops with 16 GB of memory."

    def test_good_files(self):
        found = upload.tender(("My Tender.txt", self.TEXT), [("Ash Ltd <b>.txt", self.TEXT)])["UPLOAD"]
        self.assertEqual((found["title"], list(found["bids"])), ("Uploaded tender my-tender", ["ash-ltd-b"]))

    def test_bad_files(self):
        good = ("t.txt", self.TEXT)
        for bids in ([], [("a.txt", b"")], [("a.pdf", b"not a pdf")], [("a.txt", b"\xff\xfe\x00 a b c d e f")],
                     [("a.txt", b"word " * 20000)], [("a.txt", self.TEXT), ("A.txt", self.TEXT)]):
            with self.assertRaises(upload.BadFile):
                upload.tender(good, bids)


if __name__ == "__main__":
    unittest.main()
