"""Each builder fits one corpus and returns a function ranking document indices."""
from collections import Counter
from math import log
from sklearn.feature_extraction.text import TfidfVectorizer


def ordered(scores):
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))


def tfidf(docs):
    v = TfidfVectorizer(stop_words="english", sublinear_tf=True)
    try:
        x = v.fit_transform(docs)
    except ValueError as exc:
        if "empty vocabulary" in str(exc):
            return lambda q: list(range(len(docs)))
        raise
    return lambda q: ordered((x @ v.transform([q]).T).toarray().ravel())


def bm25(docs):
    tokenize = TfidfVectorizer(stop_words="english").build_analyzer()
    counts = [Counter(tokenize(d)) for d in docs]
    lengths = [sum(c.values()) for c in counts]
    n = len(docs)
    mean_len = sum(lengths) / n or 1
    df = Counter(w for c in counts for w in c)
    k, b = 1.5, 0.75

    def rank(query):
        scores = [0.0] * n
        for term in sorted(set(tokenize(query))):
            weight = log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            for i, c in enumerate(counts):
                freq = c[term]
                norm = k * (1 - b + b * lengths[i] / mean_len)
                scores[i] += weight * freq * (k + 1) / (freq + norm)
        return ordered(scores)
    return rank


def fuse(docs):
    rankers = [tfidf(docs), bm25(docs)]

    def rank(query):
        scores = [0.0] * len(docs)
        for model in rankers:
            for pos, idx in enumerate(model(query), 1):
                scores[idx] += 1 / (60 + pos)
        return ordered(scores)
    return rank
