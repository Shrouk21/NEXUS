"""The judge, the human sheet and the ablation table, with scripted models."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import answers


class AnswerTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name, file in (("SAVED", "a.json"), ("SHEET", "s.csv"), ("KEY", "k.json")):
            p = patch.object(answers, name, self.folder / file)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(answers, "report", lambda name, lines, data: self.reports.append(data))
        p.start()
        self.addCleanup(p.stop)
        self.reports = []

    def save(self, finished=True):
        rows = [dict(id=f"Q{i}", question=f"question {i}", reference="r", grades={
            "search": dict(reason="", score=2), "no search": dict(reason="", score=i % 3)},
            answers={"search": f"=good {i}", "no search": f"bad {i}"}) for i in range(1, 21)]
        answers.SAVED.write_text(json.dumps(dict(rows=rows, finished=finished)), encoding="utf-8")

    def test_judge_maps_the_hidden_order_back(self):
        class Fixed:
            def __init__(self, swap):
                self.swap = swap

            def shuffle(self, items):
                if self.swap:
                    items.reverse()

        def ask(step, prompt, content, model, check, route):
            self.assertEqual(route, "judge")
            self.assertNotIn("search", content)      # the judge must not learn which system it is
            first = content.index("GOOD") < content.index("BAD")
            high, low = answers.Grade(reason="", score=2), answers.Grade(reason="", score=0)
            return answers.Grades(a=high if first else low, b=low if first else high), []
        for swap in (False, True):
            with patch.object(answers.ai, "ask", ask):
                got = answers.judge(dict(q="q", ref=None), {"search": "GOOD", "no search": "BAD"}, Fixed(swap))
            self.assertEqual((got["search"]["score"], got["no search"]["score"]), (2, 0))

    def test_no_sheet_from_a_paused_run(self):
        self.save(finished=False)
        self.assertRaises(SystemExit, answers.sheet)
        self.assertFalse(answers.SHEET.exists())

    def test_sheet_and_agreement(self):
        self.save()
        answers.sheet()
        with answers.SHEET.open(encoding="utf-8-sig", newline="") as file:
            table = list(csv.reader(file))
        self.assertEqual(len(table), 16)
        self.assertFalse(any(cell.startswith("=") for row in table for cell in row))
        self.assertRaises(SystemExit, answers.sheet)     # never overwrites grades
        self.assertRaises(SystemExit, answers.agree)     # nothing is graded yet
        key = json.loads(answers.KEY.read_text(encoding="utf-8"))
        self.assertEqual({k["judge"] for k in key.values()}, {0, 1, 2})
        for row in table[1:]:
            row[4] = str(key[row[0]]["judge"])
        for delimiter in ",;":
            with answers.SHEET.open("w", encoding="utf-8-sig", newline="") as file:
                csv.writer(file, delimiter=delimiter).writerows(table)
            answers.agree()
            self.assertEqual((self.reports[-1]["same"], self.reports[-1]["kappa"]), (1, 1))

    def test_kappa(self):
        same, kappa = answers.agreement([0, 0, 2, 2], [0, 2, 0, 2])
        self.assertEqual((same, kappa), (0.5, 0))
        self.assertLess(answers.agreement([0, 2], [2, 0])[1], 0)


if __name__ == "__main__":
    unittest.main()
