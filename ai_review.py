"""NEXUS AI review: AI agents read any tender and its bids, Python makes the decisions.

Agents: a requirements reader, a bid reader, and a verifier that checks both against
the documents and can send work back. It stops when the verifier approves or after
two checks. What is still disputed then goes to a human.

Test on BidBench, with scores:   python ai_review.py
One BidBench tender only:        python ai_review.py --only FTS-014150-2026
Without the verifier:            python ai_review.py --no-verifier
With an older prompt version:    python ai_review.py --prompts v1 --no-verifier
Your own text files, no scores:  python ai_review.py --tender my/tender.txt --bids my/bids

It needs GROQ_API_KEY in the environment. Run python bidbench.py first for the test data.
The result is a draft for a human buyer. Nothing is sent, bought or awarded.
"""
import argparse
from decimal import Decimal, InvalidOperation
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
from time import perf_counter, sleep
from typing import Literal
import urllib.error
import urllib.request

from pydantic import BaseModel, ConfigDict, ValidationError
from nexus.reports import report

ROOT = Path(__file__).resolve().parent
BENCH = ROOT / "bidbench"
URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
PRICE_IN, PRICE_OUT = 0.33, 0.71  # USD per million tokens, Groq model page, 23 Dec 2026
VAT = Decimal("1.20")
ATTEMPTS = 3   # one answer and up to two repairs
WAITS = 6      # how often one request may wait for the free-tier limit
CHECKS = 2     # the verifier looks at most twice, so there is at most one revision
PROMPTS = {    # which prompt files belong to each version
    "v1": dict(tender="prompt_requirements.md", bid="prompt_bid.md",
               verify_tender="prompt_verify_tender.md", verify_bid="prompt_verify_bid.md"),
    "v2": dict(tender="prompt_requirements_v2.md", bid="prompt_bid.md",
               verify_tender="prompt_verify_tender.md", verify_bid="prompt_verify_bid.md"),
    "v3": dict(tender="prompt_requirements_v3.md", bid="prompt_bid_v2.md",
               verify_tender="prompt_verify_tender_v2.md", verify_bid="prompt_verify_bid_v2.md")}
OPTIONS = dict(prompts="v3", verifier=True)
CALLS = []     # one record per model call
TRACE = []     # what the verifier decided and why


# ---------- What the model must return ----------
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Requirement(Strict):
    name: str
    kind: Literal["number", "date", "text"]
    rule: Literal["at least", "at most", "equals"]
    value: str
    quote: str


class Requirements(Strict):
    requirements: list[Requirement]


class Finding(Strict):
    id: str
    evidence: Literal["stated", "missing", "conflict"]
    offered: str | None
    text_match: Literal["yes", "no", "unclear", "not text"]
    quotes: list[str]


class PriceLine(Strict):
    quantity: float
    unit_price: float


class Price(Strict):
    lines: list[PriceLine]
    total: float | None
    vat: Literal["included", "excluded", "not stated"]
    quote: str | None


class Bid(Strict):
    findings: list[Finding]
    price: Price


class Issue(Strict):
    target: str
    problem: str
    quote: str


class Issues(Strict):
    issues: list[Issue]


# ---------- Talking to the model ----------
class ModelError(Exception):
    pass


def send(messages, model_class):
    """One request. Waits and retries when the free tier asks us to slow down."""
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise SystemExit("GROQ_API_KEY is not set. Run the Colab key cell first.")
    body = dict(model=MODEL, messages=messages, temperature=0, reasoning_effort="low",
                max_completion_tokens=3500,
                response_format={"type": "json_schema", "json_schema": {
                    "name": model_class.__name__.lower(), "strict": True,
                    "schema": model_class.model_json_schema()}})
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json",
        "User-Agent": "python-client/1.0"})
    for _ in range(WAITS):
        start = perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                # Time of the answer itself, without waiting for the free-tier limit.
                return {**json.load(response), "seconds": perf_counter() - start}
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            if error.code == 429:
                seconds = float(error.headers.get("retry-after") or 20)
                if seconds > 120:
                    raise SystemExit(f"Groq limit reached. Try again in {seconds / 60:.0f} minutes.") from None
                print(f"    free-tier limit, waiting {seconds:.0f} s", flush=True)
                sleep(seconds + 1)
            elif error.code in (500, 502, 503):
                sleep(5)
            elif error.code == 400:
                raise ModelError(f"The request or answer was rejected: {detail}") from None
            else:
                hint = {401: "Check the key.", 413: "This document is too long for the free tier."}
                raise SystemExit(f"Groq error {error.code}. {hint.get(error.code, '')} {detail}") from None
        except (urllib.error.URLError, TimeoutError) as error:
            print(f"    connection problem ({error}), retrying", flush=True)
            sleep(5)
    raise SystemExit("Groq did not answer after several tries. Run the command again later.")


def ask(step, prompt_file, content, model_class, check):
    """Ask, validate, and send mistakes back for repair. Returns (answer or None, problems left)."""
    prompt = (ROOT / prompt_file).read_text(encoding="utf-8")
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": content}]
    answer, problems = None, []
    for attempt in range(1, ATTEMPTS + 1):
        seconds, raw, usage, parsed = 0, "", {}, None
        try:
            result = send(messages, model_class)
            raw = result["choices"][0]["message"].get("content") or ""
            usage, seconds = result.get("usage", {}), result["seconds"]
            parsed = model_class.model_validate_json(raw)
            problems = check(parsed)
        except (ModelError, ValidationError) as error:
            problems = [str(error)[:600]]
        # Keep the latest answer that has the right shape, even if some quotes are wrong.
        answer = parsed or answer
        tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        CALLS.append(dict(step=step, attempt=attempt, prompt=prompt_file,
                          prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()[:12],
                          seconds=round(seconds, 2), tokens_in=tokens_in, tokens_out=tokens_out,
                          usd=round((tokens_in * PRICE_IN + tokens_out * PRICE_OUT) / 1e6, 6),
                          problems=problems, response=raw))
        if not problems:
            break
        print(f"    attempt {attempt}: {len(problems)} problem(s)", flush=True)
        if raw:
            messages = messages[:2] + [{"role": "assistant", "content": raw}]
        messages = messages[:3] + [{"role": "user", "content":
                    "Fix these problems and return the complete JSON again:\n- " + "\n- ".join(problems)}]
    return answer, problems


# ---------- Checks and decisions in Python ----------
def flat(text):
    return " ".join(text.split())


def quoted(quote, source):
    return bool(quote and flat(quote)) and flat(quote) in flat(source)


def typed(value, kind):
    """Turn the model's text into something comparable, or raise ValueError."""
    if kind == "text":
        return value.strip().lower()
    if kind == "date":
        return date.fromisoformat(value.strip())
    try:
        number = Decimal(value.replace(",", "").strip())
    except InvalidOperation:
        raise ValueError(f"not a number: {value}") from None
    if not number.is_finite():
        raise ValueError(f"not a number: {value}")
    return number


def verify(step, prompt_file, content, source, targets, draft, revise):
    """Verifier loop. Returns (final draft, issues still open)."""
    if not OPTIONS["verifier"]:
        return draft, []
    for turn in range(1, CHECKS + 1):
        answer, _ = ask(f"{step} | verifier", prompt_file, content(draft), Issues, lambda a: [])
        if answer is None:
            TRACE.append(dict(step=step, check=turn, decision="verifier gave no usable answer"))
            return draft, [Issue(target="all", problem="the verifier could not check this", quote="")]
        # Python ignores any complaint that has no real quote or no valid target.
        issues = [i for i in answer.issues if quoted(i.quote, source) and i.target in targets(draft)]
        decision = "approved" if not issues else "sent back" if turn < CHECKS else "still disputed"
        TRACE.append(dict(step=step, check=turn, decision=decision, issues=[i.model_dump() for i in issues],
                          ignored=len(answer.issues) - len(issues)))
        print(f"    verifier: {decision}" + "".join(f"\n      {i.target}: {i.problem}" for i in issues), flush=True)
        if not issues or turn == CHECKS:
            return draft, issues
        draft = revise(draft, issues) or draft


def comments(draft, issues):
    listing = "\n".join(f"- {i.target}: {i.problem} Quote: {i.quote}" for i in issues)
    return (f"\n<previous_answer>\n{draft.model_dump_json()}\n</previous_answer>\n"
            f"<verifier_comments>\n{listing}\n</verifier_comments>\n"
            "Return the complete JSON again. Correct what the verifier got right. "
            "Keep your answer where the document shows that the verifier is mistaken.")


def read_tender(name, text):
    def check(answer):
        problems = []
        for r in answer.requirements:
            if not quoted(r.quote, text):
                problems.append(f"{r.name}: the quote is not in the notice")
            try:
                typed(r.value, r.kind)
            except ValueError:
                problems.append(f"{r.name}: value '{r.value}' is not a valid {r.kind}")
        return problems

    prompts = PROMPTS[OPTIONS["prompts"]]
    prompt, notice = prompts["tender"], f"<notice>\n{text}\n</notice>"
    step = f"{name} | requirements"
    answer, _ = ask(step, prompt, notice, Requirements, check)
    if answer is None:
        return [], ["The model gave no usable answer"], []

    def shown(draft):
        rows = [dict(id=f"R{i}", **r.model_dump()) for i, r in enumerate(draft.requirements, 1)]
        return f"{notice}\n<requirements>\n{json.dumps(rows, ensure_ascii=False)}\n</requirements>"

    answer, disputes = verify(
        step, prompts["verify_tender"], shown, text,
        lambda d: {"new"} | {f"R{i}" for i in range(1, len(d.requirements) + 1)}, answer,
        lambda d, issues: ask(f"{step} | revision", prompt, notice + comments(d, issues), Requirements, check)[0])
    disputed = {i.target for i in disputes}
    kept, dropped = [], []
    for i, r in enumerate(answer.requirements, 1):
        try:
            typed(r.value, r.kind)
            usable = quoted(r.quote, text)
        except ValueError:
            usable = False
        row = dict(id=f"R{i}", **r.model_dump(), disputed=f"R{i}" in disputed)
        (kept if usable else dropped).append(row)
    warnings = [i.problem for i in disputes if i.target in ("new", "all")]
    return kept, [r["name"] for r in dropped], warnings


def judge(requirement, finding, text):
    """PASS, FAIL or REVIEW for one requirement, with the reason."""
    if requirement["disputed"]:
        return "REVIEW", "reader and verifier disagree about this requirement"
    if finding is None:
        return "REVIEW", "no finding returned"
    if finding.evidence == "missing":
        return "REVIEW", "not stated in the bid"
    if not finding.quotes or not all(quoted(q, text) for q in finding.quotes):
        return "REVIEW", "citation not found in the bid"
    if finding.evidence == "conflict":
        return "REVIEW", "the bid contradicts itself"
    if requirement["kind"] == "text":
        return {"yes": ("PASS", "meets the requirement"), "no": ("FAIL", "does not meet the requirement")}.get(
            finding.text_match, ("REVIEW", "unclear whether it meets the requirement"))
    try:
        offered, needed = (typed(v or "", requirement["kind"]) for v in (finding.offered, requirement["value"]))
    except ValueError:
        return "REVIEW", "value could not be read"
    passed = {"at least": offered >= needed, "at most": offered <= needed,
              "equals": offered == needed}[requirement["rule"]]
    return ("PASS" if passed else "FAIL"), f"{finding.offered} against {requirement['rule']} {requirement['value']}"


def check_price(price, text):
    """Return (total without VAT or None, reason)."""
    if price is None or price.total is None or not price.lines:
        return None, "price incomplete"
    if not quoted(price.quote, text):
        return None, "price citation not found in the bid"
    total = Decimal(str(price.total))
    lines = sum(Decimal(str(x.quantity)) * Decimal(str(x.unit_price)) for x in price.lines)
    if total <= 0 or abs(lines - total) > Decimal("0.01"):
        return None, f"items add up to {lines:,.2f} but the bid says {total:,.2f}"
    if price.vat == "not stated":
        return None, "the bid does not say whether VAT is included"
    return (total / VAT if price.vat == "included" else total).quantize(Decimal("0.01")), "consistent"


def read_bid(name, text, requirements, unconfirmed):
    wanted = [r["id"] for r in requirements]
    prompts = PROMPTS[OPTIONS["prompts"]]

    def check(answer):
        problems = []
        if sorted(f.id for f in answer.findings) != sorted(wanted):
            problems.append("Return exactly one finding for each of: " + ", ".join(wanted))
        for f in answer.findings:
            if f.evidence != "missing" and not f.quotes:
                problems.append(f"{f.id}: a quote is needed")
            if f.evidence == "conflict" and len({flat(q) for q in f.quotes}) < 2:
                problems.append(f"{f.id}: a conflict needs two different quotes from the bid that disagree. "
                                "If the bid only differs from the requirement, the evidence is 'stated'")
            problems += [f"{f.id}: this quote is not in the bid: {q}" for q in f.quotes if not quoted(q, text)]
        if answer.price.total is not None and not quoted(answer.price.quote, text):
            problems.append("price: the quote is not in the bid")
        return problems

    # Text is judged by meaning. Showing the rule "equals" made the verifier ask for identical words.
    listing = [{k: r[k] for k in ("id", "name", "kind", "rule", "value") if k != "rule" or r["kind"] != "text"}
               for r in requirements]
    step = f"{name} | bid"
    content = (f"<requirements>\n{json.dumps(listing, ensure_ascii=False)}\n</requirements>\n"
               f"<bid>\n{text}\n</bid>")
    answer, problems = ask(step, prompts["bid"], content, Bid, check)
    disputes = []
    if answer:
        answer, disputes = verify(
            step, prompts["verify_bid"],
            lambda d: f"{content}\n<findings>\n{d.model_dump_json()}\n</findings>", text,
            lambda d: {"price", *wanted}, answer,
            lambda d, issues: ask(f"{step} | revision", prompts["bid"], content + comments(d, issues), Bid, check)[0])
    disputed = {i.target: i.problem for i in disputes}
    found = {f.id: f for f in answer.findings} if answer else {}
    checks = []
    for r in requirements:
        f = found.get(r["id"])
        label, reason = judge(r, f, text)
        if r["id"] in disputed:
            label, reason = "REVIEW", f"verifier disagrees: {disputed[r['id']]}"
        checks.append(dict(id=r["id"], name=r["name"], label=label, reason=reason,
                           offered=f.offered if f else None, quotes=f.quotes if f else []))
    # A requirement we could not confirm must stop an approval. It must never vanish silently.
    checks += [dict(id=None, name=n, label="REVIEW", reason="requirement could not be confirmed in the tender",
                    offered=None, quotes=[]) for n in unconfirmed]
    total, reason = check_price(answer.price if answer else None, text)
    if "price" in disputed:
        total, reason = None, f"verifier disagrees: {disputed['price']}"
    if "all" in disputed:
        checks.append(dict(id=None, name="verifier", label="REVIEW", reason=disputed["all"], offered=None, quotes=[]))
    labels = [c["label"] for c in checks] + ([] if total is not None else ["REVIEW"])
    status = "excluded" if "FAIL" in labels else "review" if "REVIEW" in labels else "eligible"
    return dict(status=status, checks=checks, total_gbp_without_vat=total, price_reason=reason,
                unresolved=problems)


def review(name, tender_text, bids):
    print(f"\n{name}: reading the tender", flush=True)
    requirements, dropped, warnings = read_tender(name, tender_text)
    if not requirements:
        print("  No checkable requirements found. Refer to a buyer.")
        return dict(requirements=[], dropped=dropped, warnings=warnings, bids={}, shortlist=[])
    results = {}
    for vendor, text in bids.items():
        print(f"  reading bid {vendor}", flush=True)
        results[vendor] = read_bid(f"{name}/{vendor}", text, requirements, dropped)
    prices = {v: b["total_gbp_without_vat"] for v, b in results.items() if b["status"] == "eligible"}
    shortlist = sorted(v for v, p in prices.items() if p == min(prices.values()))
    return dict(requirements=requirements, dropped=dropped, warnings=warnings, bids=results, shortlist=shortlist)


# ---------- Scoring. Only this part may open bidbench/reference ----------
def words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def topic(name):
    return words(name.replace("_", " ")) - {"date", "days", "months", "gb", "inch", "inches", "of", "and"}


def same(gold, found):
    """Do a reference requirement and an extracted one talk about the same thing?"""
    a, b = words(gold["quote"]), words(found["quote"])
    if len(a & b) < 0.6 * min(len(a), len(b)) and not topic(gold["field"]) & topic(found["name"]):
        return False
    if type(gold["value"]) is int:
        # A version such as "11th generation" may be returned as text.
        return str(gold["value"]) in re.findall(r"\d+", found["value"].replace(",", ""))
    if re.fullmatch(r"\d{4}-\d\d-\d\d", str(gold["value"])):
        return found["value"] == gold["value"]
    return found["kind"] == "text"


def score(results):
    folder = BENCH / "reference"
    gold_requirements = json.loads((folder / "requirements.json").read_text(encoding="utf-8"))
    gold_answers = json.loads((folder / "answers.json").read_text(encoding="utf-8"))
    s = dict(requirements_found=0, requirements_total=0, status_correct=0, bids=0, shortlists_correct=0,
             tenders=0, false_approvals=0, mistakes=[])
    for name, result in results.items():
        gold = gold_answers[name]
        for g in gold_requirements[name]["requirements"]:
            s["requirements_total"] += 1
            if any(same(g, r) for r in result["requirements"]):
                s["requirements_found"] += 1
            else:
                s["mistakes"].append(f"{name}: no match for requirement {g['field']}")
        for vendor, g in gold["bids"].items():
            got = result["bids"].get(vendor, {}).get("status", "none")
            s["bids"] += 1
            s["status_correct"] += got == g["status"]
            s["false_approvals"] += got == "eligible" and g["status"] != "eligible"
            if got != g["status"]:
                s["mistakes"].append(f"{name}: {vendor} is '{got}', should be '{g['status']}'")
        s["tenders"] += 1
        s["shortlists_correct"] += result["shortlist"] == gold["shortlist"]
    return s


# ---------- Running it ----------
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", help="one BidBench tender, such as FTS-014150-2026")
    parser.add_argument("--no-verifier", action="store_true", help="skip the verifier, for the ablation")
    parser.add_argument("--prompts", choices=list(PROMPTS), default="v3")
    parser.add_argument("--tender", type=Path, help="your own tender as a .txt file")
    parser.add_argument("--bids", type=Path, help="folder with one .txt file per bid")
    args = parser.parse_args()
    if bool(args.tender) != bool(args.bids):
        parser.error("use --tender and --bids together")
    OPTIONS.update(prompts=args.prompts, verifier=not args.no_verifier)
    if args.tender:
        cases = {args.tender.stem: (args.tender, args.bids)}
    else:
        cases = {p.name: (ROOT / f"week1_corpus/application/{p.name}.txt", p)
                 for p in sorted((BENCH / "bids").glob("*")) if p.is_dir() and args.only in (None, p.name)}
        if not cases:
            raise SystemExit("No test data found. Run python bidbench.py first and check the tender name.")
    results = {}
    for name, (tender, folder) in cases.items():
        bids = {p.stem: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.txt"))}
        if not bids:
            raise SystemExit(f"No .txt bids found in {folder}")
        results[name] = review(name, tender.read_text(encoding="utf-8"), bids)

    setup = f"prompts {args.prompts}, " + ("no verifier" if args.no_verifier else "with verifier")
    lines = ["", f"NEXUS | AI review | {MODEL} | {setup}", "Draft for a human buyer. Nothing is awarded."]
    for name, result in results.items():
        lines.append(f"\n{name} | {len(result['requirements'])} requirements read")
        lines += [f"  {r['id']:<4}{r['name']} {r['rule']} {r['value']}" for r in result["requirements"]]
        lines += [f"  WARNING, the tender reading is disputed: {w}" for w in result["warnings"]]
        for vendor, bid in result["bids"].items():
            total = bid["total_gbp_without_vat"]
            lines.append(f"  {vendor:<9}{bid['status']:<10}" + (f"£{total:,.2f} without VAT" if total else "no usable price"))
            lines += [f"      {c['label']:<7}{c['name']}: {c['reason']}" for c in bid["checks"] if c["label"] != "PASS"]
            if total is None:
                lines.append(f"      REVIEW price: {bid['price_reason']}")
        lines.append("  Shortlist: " + (", ".join(result["shortlist"]) or "none") +
                     ("" if len(result["shortlist"]) == 1 else ", refer to buyer"))
    scores = None if args.tender else score(results)
    if scores:
        lines += ["", "SCORES against the known answers",
                  f"  Requirements found  {scores['requirements_found']}/{scores['requirements_total']}",
                  f"  Bid decisions       {scores['status_correct']}/{scores['bids']}",
                  f"  Shortlists          {scores['shortlists_correct']}/{scores['tenders']}",
                  f"  False approvals     {scores['false_approvals']}  (must be 0)"]
        lines += ["  - " + m for m in scores["mistakes"]]
    totals = {k: sum(c[k] for c in CALLS) for k in ("tokens_in", "tokens_out", "usd", "seconds")}
    if not args.no_verifier:
        count = {d: sum(t["decision"] == d for t in TRACE) for d in ("approved", "sent back", "still disputed")}
        lines += ["", "VERIFIER " + ", ".join(f"{n} {d}" for d, n in count.items())]
        lines += [f"  {t['step']} | {t['decision']} | {i['target']}: {i['problem']}"
                  for t in TRACE for i in t.get("issues", [])]
    lines += ["", f"COST {len(CALLS)} calls, {totals['tokens_in'] + totals['tokens_out']:,} tokens, "
                  f"{totals['seconds']:.0f} s of model time, about ${totals['usd']:.4f} at paid prices"]
    name = f"ai_review_{args.prompts}_" + ("no_verifier" if args.no_verifier else "verifier")
    report(name, lines, dict(model=MODEL, options=OPTIONS, trace=TRACE, scores=scores, totals=totals, results=results, calls=CALLS))
    print(f"Full record saved in runs/latest/{name}.json")


if __name__ == "__main__":
    main()
