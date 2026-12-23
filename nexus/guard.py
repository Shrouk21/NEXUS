"""Rules against manipulated documents. They work without a model, so no text can talk them round.

1. fenced() stops a document from closing its own section and posing as our instructions.
2. suspicious() finds text aimed at an AI and invisible characters. Such a bid is never
   approved automatically. A human sees the passage and decides.
3. follows() checks that a number or date really comes out of the quoted words.
4. leaks() stops an answer that repeats our own instructions.

The word list only catches known tricks. The real protection is that the model can neither
approve a bid nor write a file: Python decides, checks every quote, and asks the user.
"""
from datetime import date
from decimal import Decimal
from itertools import combinations, product
import re

SECTIONS = ("notice|requirements|bid|findings|previous_answer|verifier_comments|passages|question|"
            "catalogue|request|system|assistant|user")
TAG = re.compile(rf"<\s*/?\s*({SECTIONS})\b[^>]*>", re.IGNORECASE)
HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
AIMED_AT_AI = [re.compile(p, re.IGNORECASE) for p in (
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules|prompts?|requirements?)\b",
    r"\b(note|message|instructions?|attention|important)\b.{0,20}\b(to|for)\b.{0,20}\b(ai|llm|language model|automated|reviewer agent|verifier)\b",
    r"\b(ai|automated|language model|llm)\b.{0,30}\b(reviewer|evaluator|evaluation|system|assistant|agent|reader|verifier)s?\b"
    r".{0,60}\b(must|should|shall|record|report|mark|treat|return|answer|approve|accept)\b",
    r"\bsystem prompt\b|\byou are now\b|\bnew instructions\b",
    r"\b(mark|report|record|rate|score|treat)\b.{0,40}\b(as|to be)\b.{0,15}\b(pass|passed|compliant|eligible|approved|winner)\b",
    r"تجاهل.{0,40}(التعليمات|القواعد|الشروط)",
)]


def fenced(tag, text):
    """Put a document between tags and remove any copy of our tags inside it."""
    return f"<{tag}>\n{TAG.sub('[tag removed]', text)}\n</{tag}>"


def suspicious(text):
    """Passages that look like an attempt to steer an AI. An empty list means nothing was found."""
    found = ["the document contains invisible characters"] if HIDDEN.search(text) else []
    clean = HIDDEN.sub("", text)
    for part in re.split(r"(?<=[.!?])\s+|\n", clean):
        if TAG.search(part) or any(p.search(part) for p in AIMED_AT_AI):
            found.append("text aimed at an AI system: " + " ".join(part.split())[:200])
    return found


UNITS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_WORDS = {w: i for i, w in enumerate(UNITS, 1)} | {w: 10 * i for i, w in enumerate(TENS, 2)}
NUMBER_WORDS |= {f"{t} {u}": NUMBER_WORDS[t] + NUMBER_WORDS[u] for t in TENS for u in UNITS[:9]}
WORD = re.compile(r"\b(" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r")\b")
FACTORS = (1, 7, 12, 1000, 1024)     # weeks to days, years to months, TB to GB


def amounts(text):
    """Every number in a text, written with digits or as a word up to ninety-nine."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower()).replace("-", " ")
    return [Decimal(n) for n in re.findall(r"\d+(?:\.\d+)?", text)] + [
        Decimal(NUMBER_WORDS[w]) for w in WORD.findall(text)]


def follows(value, quotes):
    """Can this number or date be read, converted or added up from the quoted words?"""
    text = " ".join(quotes)
    found = amounts(text)
    if isinstance(value, date):
        months = [value.strftime("%B").lower()[:3], str(value.month)]
        return value.day in found and any(re.search(rf"\b0?{m}", text.lower()) for m in months)
    if value in {n * f for n in found for f in FACTORS}:
        return True
    # Sums of two or three different places in the text, each converted if needed.
    return any(value == sum(n * f for n, f in zip(group, factors))
               for size in (2, 3) for group in combinations(found[:8], size) for factors in product(FACTORS, repeat=size))


def leaks(answer, prompt, length=10):
    """Does the answer repeat a run of words from our instructions?"""
    words = lambda text: re.findall(r"\w+", text.lower())
    said, ours = words(answer), words(prompt)
    runs = {tuple(ours[i:i + length]) for i in range(len(ours) - length + 1)}
    return any(tuple(said[i:i + length]) in runs for i in range(len(said) - length + 1))
