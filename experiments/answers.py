"""How good are the answers? Search against no search, graded by an AI judge and by people.

    python -m experiments.answers --run     20 questions, two systems, one judge. About 40 requests
                                            to the main model and 20 to the judge. Can be continued.
    python -m experiments.answers --sheet   write 15 answers to results/human_grades.csv for people to grade
    python -m experiments.answers --agree   compare the people's grades with the judge's

14 questions have an answer in the notices and 6 do not. The judge comes from another model
family, sees the correct answer, and does not know which system wrote which answer.
"""
import argparse
import csv
import json
import random
from statistics import mean
from typing import Literal

import nexus_ask
from nexus import guard, models, rag
from nexus.registry import ROOT
from nexus.reports import dump, report

ai = nexus_ask.ai
QUESTIONS = ROOT / "experiments/answer_questions.json"
SAVED = ROOT / "results/answers.json"
SHEET = ROOT / "results/human_grades.csv"
KEY = ROOT / "results/human_grades_key.json"    # which system wrote which answer
UNKNOWN = "The documents do not say."
SYSTEMS = ("search", "no search")


class Plain(ai.Strict):
    answer: str


class Grade(ai.Strict):
    reason: str
    score: Literal[0, 1, 2]


class Grades(ai.Strict):
    a: Grade
    b: Grade


def as_text(result):
    """What a user would read, without the citations, so that both systems look alike."""
    if not result["statements"]:
        return UNKNOWN
    return " ".join(s["text"] for s in result["statements"]) + (f" Not answered: {result['missing']}" if result["missing"] else "")


def judge(item, answers, rng):
    order = list(SYSTEMS)
    rng.shuffle(order)
    content = "\n".join((guard.fenced("question", item["q"]), f"<correct_answer>\n{item['ref'] or UNKNOWN}\n</correct_answer>",
                         f"<answer_a>\n{answers[order[0]]}\n</answer_a>", f"<answer_b>\n{answers[order[1]]}\n</answer_b>"))
    grades, _ = ai.ask("judge", "prompt_judge.md", content, Grades, lambda g: [], "judge")
    if grades is None:
        return None
    return {order[0]: grades.a.model_dump(), order[1]: grades.b.model_dump()}


def run():
    items, index = json.loads(QUESTIONS.read_text(encoding="utf-8")), rag.Index(rag.notices())
    rng, rows, stopped = random.Random(2026), [], None
    for number, item in enumerate(items, 1):
        try:
            found = nexus_ask.answer(item["q"], index)
            plain, _ = ai.ask("no search", "prompt_answer_no_rag.md", guard.fenced("question", item["q"]), Plain, lambda a: [])
            answers = {"search": as_text(found), "no search": plain.answer if plain else "No usable answer."}
            grades = judge(item, answers, rng)
        except ai.Unavailable as reason:
            stopped = str(reason)
            break
        right_source = item["source"] is None or any(
            c["source"] == item["source"] for s in found["statements"] for c in s["citations"])
        rows.append(dict(id=f"Q{number}", question=item["q"], reference=item["ref"] or UNKNOWN, answerable=item["ref"] is not None,
                         status=found["status"], right_source=right_source, answers=answers, grades=grades,
                         citations=[c for s in found["statements"] for c in s["citations"]]))
        print(f"Q{number} " + ", ".join(f"{s} {grades[s]['score'] if grades else 'not graded'}" for s in SYSTEMS), flush=True)
    dump(SAVED, dict(model=ai.MODEL, judge=models.JUDGE, finished=stopped is None, rows=rows))
    graded = [r for r in rows if r["grades"]]
    lines = [f"NEXUS | ANSWER QUALITY | {ai.MODEL} | judge {models.JUDGE}", "Scores: 2 right, 1 partly right, 0 wrong"]
    if stopped:
        lines.append(f"PAUSED after {len(rows)} of 20 questions: {stopped} Run the same command later to continue.")
    lines.append(f"{'System':<12}{'14 with an answer':>19}{'6 without':>12}{'All':>8}{'Fully right':>13}")
    for s in SYSTEMS:
        def average(group):
            return f"{mean(r['grades'][s]['score'] for r in group):.2f}" if group else "-"
        lines.append(f"{s:<12}{average([r for r in graded if r['answerable']]):>19}{average([r for r in graded if not r['answerable']]):>12}"
                     f"{average(graded):>8}{sum(r['grades'][s]['score'] == 2 for r in graded):>10}/{len(graded)}")
    known = [r for r in rows if r["answerable"]]
    lines.append(f"Search cited the right tender in {sum(r['right_source'] for r in known)}/{len(known)} questions with an answer.")
    totals = {route: [c for c in ai.CALLS if c["model"] == name] for route, name in (("main", ai.MODEL), ("judge", models.JUDGE))}
    lines += [f"{route}: {len(c)} calls, about ${sum(x['usd'] for x in c):.4f} at paid prices" for route, c in totals.items()]
    report("answers", lines, dict(rows=rows, finished=stopped is None))


def sheet():
    """15 answers in random order. People see neither the system nor the judge's score."""
    if SHEET.exists():
        raise SystemExit(f"{SHEET} exists already. Delete or rename it first, so that no grades are lost.")
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    if not saved["finished"]:
        raise SystemExit("The run is not finished. Run --run again first, then --sheet.")
    rows = [r for r in saved["rows"] if r["grades"]]
    pairs = [(r, s) for r in rows for s in SYSTEMS]
    rng = random.Random(15)
    # Take from every score the judge gave, so that the sheet is not all good answers.
    groups = [[p for p in pairs if p[0]["grades"][p[1]]["score"] == score] for score in (0, 1, 2)]
    for g in groups:
        rng.shuffle(g)
    chosen = []
    while len(chosen) < 15 and any(groups):
        for g in groups:
            if g and len(chosen) < 15:
                chosen.append(g.pop())
    rng.shuffle(chosen)
    dump(KEY, {f"G{n}": dict(question=r["id"], system=s, judge=r["grades"][s]["score"]) for n, (r, s) in enumerate(chosen, 1)})
    with SHEET.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["item", "question", "correct answer", "answer to grade", "your score (0, 1 or 2)", "comment"])
        for n, (r, s) in enumerate(chosen, 1):
            answer = r["answers"][s]
            # A leading sign such as "=" would run as a formula in Excel.
            writer.writerow([f"G{n}", r["question"], r["reference"],
                             "'" + answer if answer[:1] in "=+-@" else answer, "", ""])
    print(f"Wrote {len(chosen)} answers to {SHEET}\n2 = right, 1 = partly right, 0 = wrong or invented. Grade without opening the other files in results.")


def agreement(people, machine):
    """Share of equal grades, and weighted kappa, which removes the agreement expected by chance."""
    n, k = len(people), 3
    weight = [[(i - j) ** 2 / (k - 1) ** 2 for j in range(k)] for i in range(k)]
    seen = sum(weight[a][b] for a, b in zip(people, machine)) / n
    chance = sum(weight[i][j] * people.count(i) * machine.count(j) for i in range(k) for j in range(k)) / n ** 2
    return sum(a == b for a, b in zip(people, machine)) / n, 1 - seen / chance if chance else 1.0


def agree():
    key = json.loads(KEY.read_text(encoding="utf-8"))
    with SHEET.open(encoding="utf-8-sig", newline="") as file:
        text = file.read()
    # Excel saves with semicolons in some countries.
    table = list(csv.reader(text.splitlines(keepends=True), delimiter=";" if text.split("\n")[0].count(";") > 3 else ","))[1:]
    people, machine, lines = [], [], []
    for item, question, _, _, score, *_ in (r for r in table if r and r[0]):
        if score.strip() not in ("0", "1", "2"):
            raise SystemExit(f"{item} has no score of 0, 1 or 2 yet.")
        people.append(int(score))
        machine.append(key[item]["judge"])
        if people[-1] != machine[-1]:
            lines.append(f"  {item} people {people[-1]}, judge {machine[-1]}: {question}")
    same, kappa = agreement(people, machine)
    report("judge_agreement", [f"NEXUS | AI JUDGE AGAINST PEOPLE | {len(people)} answers",
                               f"  Same grade      {same:.0%}", f"  Weighted kappa  {kappa:.2f}  (1 is perfect, 0 is chance)",
                               f"  Average grade   people {mean(people):.2f}, judge {mean(machine):.2f}",
                               *(["Different grades:"] + lines if lines else [])],
           dict(people=people, judge=machine, same=same, kappa=kappa))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("run", "sheet", "agree"):
        parser.add_argument(f"--{name}", action="store_true")
    args = parser.parse_args()
    if args.run:
        run()
    elif args.sheet or args.agree:
        for path in [SAVED] + ([SHEET, KEY] if args.agree else []):
            if not path.exists():
                raise SystemExit(f"{path} is missing. Run the earlier step first.")
        sheet() if args.sheet else agree()
    else:
        parser.error("choose --run, --sheet or --agree")


if __name__ == "__main__":
    main()
