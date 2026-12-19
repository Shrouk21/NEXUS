"""Every passage retains a page number and an offer section identifier."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Passage:
    page: int
    section: str
    text: str


def lines(pages):
    out = []
    for page, text in enumerate(pages, 1):
        section = f"page-{page}"
        for line in map(str.strip, text.splitlines()):
            heading = re.fullmatch(r"[A-Za-z ]+\s+([A-Z]\d+)", line)
            if heading:
                section = heading[1]
            elif line:
                out.append(Passage(page, section, line))
    return out


def sections(pages):
    out = []
    for line in lines(pages):
        if out and (out[-1].page, out[-1].section) == (line.page, line.section):
            line = Passage(line.page, line.section, out.pop().text + "\n" + line.text)
        out.append(line)
    return out
