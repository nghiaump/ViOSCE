"""Deterministic disease name ⇒ catalog id mapping for free-text agents (no LLM in this step).

Order: (1) exact match on a catalog name / synonym (lower case, punctuation removed, diacritics KEPT) that points to one id; (2) the same with
diacritics removed; (3) lexical retrieval — TF-IDF cosine over syllable unigrams + bigrams (diacritics removed) of every name and synonym, best
score ≥ ``min_score``. Retired ids resolve through ``replaced_by``. Names that resolve to nothing are dropped and counted.
"""
from __future__ import annotations

import collections
import math
import re
import unicodedata

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", str(s or "")).lower()
    return " ".join(_PUNCT.sub(" ", s).replace("_", " ").split())


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", norm(s).replace("đ", "d"))
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").split())


def _feats(f: str) -> list[str]:
    w = f.split()
    return w + [a + "_" + b for a, b in zip(w, w[1:])]


class NameResolver:
    def __init__(self, diseases: dict, disease_names: list, min_score: float = 0.5):
        self.min_score = min_score

        def current(d):
            seen = set()
            while d in diseases and diseases[d].get("replaced_by") and d not in seen:
                seen.add(d)
                d = diseases[d]["replaced_by"]
            return d
        names = collections.defaultdict(set)
        for did, d in diseases.items():
            for n in (d.get("name_vi"), d.get("name_en")):
                if n:
                    names[n].add(current(did))
        for r in disease_names:
            if r.get("name"):
                names[r["name"]].add(current(r["disease_id"]))
        self.exact, self.folded = collections.defaultdict(set), collections.defaultdict(set)
        for n, ids in names.items():
            ids = {i for i in ids if i in diseases and diseases[i].get("status", "active") == "active"}
            if not ids:
                continue
            self.exact[norm(n)] |= ids
            self.folded[fold(n)] |= ids
        # lexical index: one document per (folded name, id)
        self.docs = sorted({(f, i) for f, ids in self.folded.items() for i in ids})
        df = collections.Counter()
        vecs = []
        for f, _ in self.docs:
            fs = _feats(f)
            df.update(set(fs))
            vecs.append(collections.Counter(fs))
        self.N = len(self.docs)
        self.idf = {t: math.log((1 + self.N) / (1 + c)) + 1.0 for t, c in df.items()}
        self.vecs = [self._weigh(v) for v in vecs]
        self.post = collections.defaultdict(list)
        for k, v in enumerate(self.vecs):
            for t in v:
                self.post[t].append(k)

    def _weigh(self, cnt: collections.Counter) -> dict:
        v = {t: c * self.idf.get(t, math.log(1 + self.N) + 1.0) for t, c in cnt.items()}
        n = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / n for t, x in v.items()}

    def resolve(self, name: str) -> tuple[str | None, str]:
        n = norm(name)
        if not n:
            return None, "empty"
        ids = self.exact.get(n)
        if ids and len(ids) == 1:
            return next(iter(ids)), "exact"
        f = fold(name)
        ids2 = self.folded.get(f)
        if ids2 and len(ids2) == 1:
            return next(iter(ids2)), "exact_folded"
        q = self._weigh(collections.Counter(_feats(f)))
        score = collections.Counter()
        for t, w in q.items():
            for k in self.post.get(t, ()):
                score[k] += w * self.vecs[k][t]
        if not score:
            return None, "none"
        best = max(score.values())
        if best < self.min_score:
            return None, "below_threshold"
        k = min((k for k, s in score.items() if s == best), key=lambda k: self.docs[k])
        return self.docs[k][1], "lexical"

    def map_names(self, names: list[str], max_ids: int = 30) -> tuple[list[str], list[dict]]:
        out, trace = [], []
        for nm in names:
            did, how = self.resolve(nm)
            trace.append({"name": nm, "id": did, "how": how})
            if did and did not in out:
                out.append(did)
        return out[:max_ids], trace
