"""Find the passages that answer a question: chunking, embeddings, keyword and hybrid search.

Documents are cut into passages in one of two ways. A small embedding model turns each
passage into numbers, so that passages with a similar meaning lie close together. BM25
matches exact words. Hybrid search combines both rankings.

The model is all-MiniLM-L6-v2 (Apache 2.0). It runs on a normal CPU and needs no key.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import urllib.request

import numpy as np

from . import search

ROOT = Path(__file__).resolve().parents[1]
STORE = Path(os.getenv("NEXUS_STORE") or ROOT / "local")   # model and saved embeddings
MODEL_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
MODEL_SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
WORDS = 120      # passage length. The model reads about 200 words at most.
OVERLAP = 30     # words shared by neighbouring windows
SHORT = 30       # a passage shorter than this is joined with the next section
HEADING = re.compile(r"(\d+(\.\d+)+\.?|\d+\.|Article|Annex|ANNEX|Appendix|Section|Lot|LOT)\s*\S.*|Scope")


@dataclass(frozen=True)
class Passage:
    id: str         # such as FTS-014150-2026#3
    source: str     # document name
    page: int
    heading: str
    text: str       # exact words of the document, used for quotes
    context: str    # what search sees in addition to the text


# ---------- Chunking ----------
def windows(source, pages):
    """Fixed windows of words with an overlap. Ignores the structure of the document."""
    out = []
    for page, text in enumerate(pages, 1):
        words = text.split()
        for start in range(0, max(len(words) - OVERLAP, 1), WORDS - OVERLAP):
            part = " ".join(words[start:start + WORDS])
            if part:
                out.append(Passage(f"{source}#{len(out) + 1}", source, page, "", part, ""))
    return out


def structured(source, pages):
    """Follow headings and lines. Search also sees the document title and the heading."""
    title = next((line.strip() for text in pages for line in text.splitlines() if line.strip()), source)
    out, held, heading = [], [], ""

    def close(page):
        if held:
            context = title if heading in ("", title) else f"{title} | {heading}"
            out.append(Passage(f"{source}#{len(out) + 1}", source, page, heading, "\n".join(held), context))
            held.clear()

    for page, text in enumerate(pages, 1):
        for line in map(str.strip, text.splitlines()):
            if not re.search(r"\w", line):   # empty, or only brackets and punctuation
                continue
            # A single line can be a very long paragraph, so cut it too.
            words = line.split()
            for part in [" ".join(words[i:i + WORDS]) for i in range(0, len(words), WORDS)]:
                is_heading = len(part) <= 90 and HEADING.fullmatch(part)
                size = sum(len(x.split()) for x in held)
                # A new heading starts a new passage, unless the current one is still very short.
                if size + len(part.split()) > WORDS or is_heading and size >= SHORT:
                    close(page)
                if is_heading:
                    heading = part
                held.append(part)
        close(page)
    return out


CHUNKING = {"windows": windows, "structured": structured}


# ---------- Embeddings ----------
class Embedder:
    """Loads the model on first use. Saves embeddings, so a document is embedded only once."""

    def __init__(self, store=STORE):
        self.store, self.session, self.tokenizer = Path(store), None, None

    def load(self):
        import onnxruntime
        from tokenizers import Tokenizer
        folder = self.store / "models/all-MiniLM-L6-v2"
        if not (folder / "onnx/model.onnx").exists():
            print("Downloading the embedding model once (83 MB)", flush=True)
            folder.mkdir(parents=True, exist_ok=True)
            archive = folder / "onnx.tar.gz"
            with urllib.request.urlopen(MODEL_URL, timeout=300) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != MODEL_SHA256:
                raise ValueError("The embedding model download is damaged. Run the command again.")
            archive.write_bytes(data)
            with tarfile.open(archive) as tar:
                tar.extractall(folder, filter="data")
            archive.unlink()
        self.tokenizer = Tokenizer.from_file(str(folder / "onnx/tokenizer.json"))
        self.tokenizer.enable_truncation(256)
        self.tokenizer.enable_padding()
        self.session = onnxruntime.InferenceSession(str(folder / "onnx/model.onnx"),
                                                    providers=["CPUExecutionProvider"])

    def compute(self, texts):
        if self.session is None:
            self.load()
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))   # similar lengths together is faster
        out = np.zeros((len(texts), 384), dtype=np.float32)
        for start in range(0, len(order), 32):
            ids = order[start:start + 32]
            batch = self.tokenizer.encode_batch([texts[i] for i in ids])
            tokens = np.array([b.ids for b in batch], dtype=np.int64)
            mask = np.array([b.attention_mask for b in batch], dtype=np.int64)
            hidden = self.session.run(None, dict(input_ids=tokens, attention_mask=mask,
                                                 token_type_ids=np.zeros_like(tokens)))[0]
            mean = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out[ids] = mean / np.linalg.norm(mean, axis=1, keepdims=True)
        return out

    def documents(self, texts):
        key = hashlib.sha256(json.dumps([MODEL_SHA256, texts]).encode()).hexdigest()[:24]
        path = self.store / f"embeddings/{key}.npy"
        if path.exists():
            return np.load(path)
        vectors = self.compute(texts)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp.npy")
        np.save(temporary, vectors)
        temporary.replace(path)
        return vectors


EMBEDDER = Embedder()


# ---------- Search ----------
class Index:
    """Search over a fixed set of passages with bm25, dense or hybrid ranking."""

    def __init__(self, passages, embedder=EMBEDDER):
        if not passages:
            raise ValueError("There are no passages to search.")
        self.passages, self.embedder = list(passages), embedder
        self.texts = [f"{p.context}\n{p.text}".strip() for p in self.passages]
        self.keyword = search.bm25(self.texts)
        self.vectors = None

    def rank(self, question, method="hybrid"):
        """Positions of all passages, best first."""
        if method == "bm25":
            return self.keyword(question)
        if method not in ("dense", "hybrid"):
            raise ValueError(f"Unknown search method {method!r}")
        if self.vectors is None:
            self.vectors = self.embedder.documents(self.texts)
        dense = search.ordered((self.vectors @ self.embedder.compute([question])[0]).tolist())
        if method == "dense":
            return dense
        # Reciprocal rank fusion: a passage that is high in both lists wins.
        scores = [0.0] * len(self.passages)
        for ranking in (dense, self.keyword(question)):
            for position, i in enumerate(ranking, 1):
                scores[i] += 1 / (60 + position)
        return search.ordered(scores)

    def find(self, question, k=6, method="hybrid"):
        return [self.passages[i] for i in self.rank(question, method)[:k]]


def notices(chunking="structured", folder=ROOT / "week1_corpus/application"):
    """Passages of the 32 real 2026 notices. Only these documents are used in the application."""
    return [p for path in sorted(Path(folder).glob("*.txt"))
            for p in CHUNKING[chunking](path.stem, [path.read_text(encoding="utf-8")])]


# ---------- Citation check ----------
def flat(text):
    return " ".join(text.split())


def numbers(text):
    """The whole numbers in a text. 1,200 and 1200 are the same, and so are 07 and 7."""
    return {n.lstrip("0") or "0" for n in re.findall(r"\d+", re.sub(r"(?<=\d),(?=\d)", "", text))}


def citation_problems(statement, citations, passages):
    """Why a statement is not backed by its citations. An empty list means it passed.

    citations is a list of (passage id, quote). This proves that a quote is real and that
    numbers were not invented. It cannot prove that the wording is a fair summary.
    """
    known = {p.id: flat(p.text) for p in passages}
    if not citations:
        return ["a statement needs at least one citation"]
    problems = []
    for name, quote in citations:
        if name not in known:
            problems.append(f"{name} is not one of the passages")
        elif not flat(quote) or flat(quote) not in known[name]:
            problems.append(f"this quote is not in {name}: {quote}")
    invented = numbers(statement) - numbers(" ".join(quote for _, quote in citations))
    if invented:
        problems.append("these numbers are not in the quotes: " + ", ".join(sorted(invented)))
    return problems
