"""Ask a question about the tender library and get an answer with checked citations.

    python nexus_ask.py "How soon must the HP Firefly laptops be delivered?"
    python nexus_ask.py --search-only "Which tenders ask for hearing loops?"      no key needed

Steps: hybrid search finds 6 passages, the model answers from them, Python checks every
quote and number. A statement that fails the check after two repairs is not shown.
"""
import argparse
import json
from typing import Literal

import nexus_request   # remembers model answers, so a repeated question is free
from nexus import guard, rag

ai = nexus_request.ai
PASSAGES = 6


class Citation(ai.Strict):
    passage: str
    quote: str


class Statement(ai.Strict):
    text: str
    citations: list[Citation]


class Answer(ai.Strict):
    status: Literal["answered", "partly", "not found"]
    statements: list[Statement]
    missing: str | None


def problems_of(statement, passages):
    return rag.citation_problems(statement.text, [(c.passage, c.quote) for c in statement.citations], passages)


def find_safely(question, index, k, method="hybrid"):
    """Search, but keep passages that try to steer an AI away from the model."""
    found = index.find(question, k, method)
    safe = [p for p in found if not guard.suspicious(p.text)]
    return safe, [p.id for p in found if p not in safe]


def answer(question, index, method="hybrid"):
    """Returns a plain dictionary, so a command line, a website or a tool can show it."""
    passages, withheld = find_safely(question, index, PASSAGES, method)
    listing = json.dumps([dict(id=p.id, document=p.context or p.source, text=p.text) for p in passages], ensure_ascii=False)

    def check(reply):
        found = [f"{s.text}: {problem}" for s in reply.statements for problem in problems_of(s, passages)]
        if (reply.status == "not found") != (not reply.statements):
            found.append("give statements if and only if the status is not 'not found'")
        return found

    reply, _ = ai.ask("answer", "prompt_answer.md",
                      guard.fenced("passages", listing) + "\n" + guard.fenced("question", question), Answer, check)
    statements = reply.statements if reply and reply.status != "not found" else []
    good = [s for s in statements if not problems_of(s, passages)]
    status = "failed" if reply is None else "not found" if not good else reply.status
    if status == "answered" and len(good) < len(statements):
        status = "partly"
    sources = {p.id: p.source for p in passages}
    return dict(question=question, status=status, missing=reply.missing if reply else None,
                removed=[s.text for s in statements if s not in good],
                statements=[dict(text=s.text, citations=[dict(passage=c.passage, source=sources[c.passage], quote=c.quote)
                                                         for c in s.citations]) for s in good],
                passages=[p.id for p in passages], withheld=withheld)


def show(result):
    if result["status"] == "failed":
        print("The model gave no usable answer. Try again.")
    if result["status"] == "not found":
        print("The documents do not answer this.")
    for s in result["statements"]:
        print(f"- {s['text']}")
        for c in s["citations"]:
            print(f"    {c['passage']}: \"{rag.flat(c['quote'])}\"")
    if result["missing"]:
        print(f"Not answered: {result['missing']}")
    if result["withheld"]:
        print(f"Withheld because they contain text aimed at an AI: {', '.join(result['withheld'])}")
    if result["removed"]:
        print(f"{len(result['removed'])} statement(s) removed because the citation check failed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--search-only", action="store_true", help="show the passages, without the model")
    parser.add_argument("--method", choices=("bm25", "dense", "hybrid"), default="hybrid")
    args = parser.parse_args()
    index = rag.Index(rag.notices())
    if args.search_only:
        for p in index.find(args.question, PASSAGES, args.method):
            print(f"\n{p.id} | {p.context}\n{rag.flat(p.text)[:300]}")
        return
    show(answer(args.question, index, args.method))


if __name__ == "__main__":
    main()
