"""Hybrid retrieval over the help articles: a vector store (FAISS, ChromaDB or a LlamaIndex index) plus
BM25, fused by reciprocal rank. Works in English and Urdu.

The default embedder hashes character n-grams, so it runs offline, needs no model download and handles
any script. Set EMBEDDINGS=fastembed:<model> to use a neural model instead (for example
fastembed:sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2)."""
from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .data import HELP

TOKEN = re.compile(r"\w+", re.UNICODE)
SENT_SPLIT = re.compile(r"(?<=[.!?؟۔])\s+|(?<=;)\s+")


def _stem(w: str) -> str:
    """A light English stemmer, so exchange/exchanges/exchanging, ship/shipping/shipped and shoe/shoes meet.
    Urdu words and numbers are left as they are."""
    if not w.isascii() or not w.isalpha() or len(w) <= 3:
        return w
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith(("sses", "shes", "ches", "xes", "zes")):
        w = w[:-2]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            if w[-1] == w[-2] and w[-1] not in "lsz":       # shipp -> ship
                w = w[:-1]
            break
    return w[:-1] if w.endswith("e") and len(w) > 3 else w


def words(text: str) -> list[str]:
    return [w.lower() for w in TOKEN.findall(text)]


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in words(text)]


# A small thesaurus for customer wording that the help articles phrase differently. Each phrase in a
# question also counts as the listed words, in search and in the relevance check.
SYNONYMS = {
    "send back": "return", "give back": "return", "bring back": "return", "take back": "return",
    "worn": "unworn wear", "used": "unworn wear", "swap": "exchange", "replace": "exchange",
    "money back": "refund", "reimburse": "refund", "guarantee": "warranty", "broken": "defect damage",
    "faulty": "defect", "delivery": "shipping", "postage": "shipping", "courier": "shipping",
    "opening": "open", "timings": "hours open", "fee": "cost price free", "charge": "cost price free",
    "how much": "cost price", "pay": "payment accept", "installment": "instalment", "voucher": "gift card",
}


def expansions(text: str) -> list[tuple[str, str]]:
    """(phrase, extra words) for each thesaurus phrase found in the text."""
    low = text.lower()
    return [(p, extra) for p, extra in SYNONYMS.items() if re.search(rf"\b{re.escape(p)}\b", low)]


def expand(text: str) -> str:
    return " ".join([text] + [extra for _, extra in expansions(text)])


def sentences(text: str) -> list[str]:
    """Split at sentence ends and semicolons; a part that starts in lower case after a semicolon is capitalised."""
    parts = [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]
    return [p[0].upper() + p[1:] if p[0].isascii() and p[0].islower() else p for p in parts]


# ---------- embedders ----------
class HashingEmbedder:
    """Character 2- to 4-gram features hashed into 4,096 dimensions, L2-normalised."""
    name = "hashing-char-ngrams"
    semantic = False

    def __init__(self, dim: int = 4096):
        from sklearn.feature_extraction.text import HashingVectorizer
        self.dim = dim
        self.vec = HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=dim, alternate_sign=False, norm="l2", lowercase=True)

    def embed(self, texts: list[str]) -> np.ndarray:
        return self.vec.transform(texts).toarray().astype("float32")


class FastEmbedEmbedder:
    semantic = True

    def __init__(self, model: str):
        from fastembed import TextEmbedding
        self.model = TextEmbedding(model)
        self.name = model

    def embed(self, texts: list[str]) -> np.ndarray:
        arr = np.array(list(self.model.embed(texts)), dtype="float32")
        return arr / np.linalg.norm(arr, axis=1, keepdims=True).clip(1e-12)


def make_embedder():
    spec = os.getenv("EMBEDDINGS", "hashing")
    if spec.startswith("fastembed:"):
        return FastEmbedEmbedder(spec.split(":", 1)[1])
    return HashingEmbedder()


# ---------- vector stores ----------
class FaissStore:
    name = "faiss"

    def __init__(self, dim: int):
        import faiss
        self.index = faiss.IndexFlatIP(dim)        # inner product on normalised vectors = cosine
        self.meta: list[dict] = []

    def add(self, vecs: np.ndarray, metas: list[dict]):
        self.index.add(vecs)
        self.meta.extend(metas)

    def search(self, vec: np.ndarray, k: int, lang: str) -> list[tuple[int, float]]:
        scores, idx = self.index.search(vec.reshape(1, -1), min(len(self.meta), k * 4))
        out = [(int(i), float(s)) for i, s in zip(idx[0], scores[0]) if i >= 0 and self.meta[i]["lang"] == lang]
        return out[:k]


class ChromaStore:
    name = "chroma"

    def __init__(self, dim: int):
        import chromadb
        from chromadb.config import Settings
        self.client = chromadb.EphemeralClient(Settings(anonymized_telemetry=False, allow_reset=True))
        import uuid
        self.col = self.client.create_collection(f"help-{uuid.uuid4().hex}", metadata={"hnsw:space": "cosine"})   # the in-memory client is shared per process
        self.n = 0

    def add(self, vecs: np.ndarray, metas: list[dict]):
        ids = [str(self.n + i) for i in range(len(metas))]
        self.col.add(ids=ids, embeddings=vecs.tolist(), metadatas=[{"lang": m["lang"], "article": m["article"]} for m in metas])
        self.n += len(metas)

    def search(self, vec: np.ndarray, k: int, lang: str) -> list[tuple[int, float]]:
        res = self.col.query(query_embeddings=[vec.tolist()], n_results=k, where={"lang": lang})
        return [(int(i), 1.0 - float(d)) for i, d in zip(res["ids"][0], res["distances"][0])]


class LlamaIndexStore:
    """LlamaIndex VectorStoreIndex over the same passages. Nodes carry the precomputed vectors and the
    language as metadata; queries pass their vector in a QueryBundle and filter by language."""
    name = "llamaindex"

    def __init__(self, dim: int, embedder=None):
        self.dim, self.embedder, self.index, self.n = dim, embedder or make_embedder(), None, 0

    def _embed_model(self):
        from llama_index.core.embeddings import BaseEmbedding
        from pydantic import PrivateAttr

        class Wrapped(BaseEmbedding):          # lets LlamaIndex embed text itself with the same embedder
            _e: object = PrivateAttr()

            def __init__(self, e, **kw):
                super().__init__(model_name=e.name, **kw)
                self._e = e

            def _get_query_embedding(self, query: str) -> list[float]:
                return self._e.embed([query])[0].tolist()

            def _get_text_embedding(self, text: str) -> list[float]:
                return self._e.embed([text])[0].tolist()

            async def _aget_query_embedding(self, query: str) -> list[float]:
                return self._get_query_embedding(query)

        return Wrapped(self.embedder)

    def add(self, vecs: np.ndarray, metas: list[dict]):
        from llama_index.core import VectorStoreIndex
        from llama_index.core.schema import TextNode
        nodes = [TextNode(id_=str(self.n + i), text=m["index_text"], embedding=v.tolist(),
                          metadata={"i": self.n + i, "lang": m["lang"], "article": m["article"]})
                 for i, (v, m) in enumerate(zip(vecs, metas))]
        if self.index is None:
            self.index = VectorStoreIndex(nodes, embed_model=self._embed_model())
        else:
            self.index.insert_nodes(nodes)
        self.n += len(metas)

    def search(self, vec: np.ndarray, k: int, lang: str) -> list[tuple[int, float]]:
        from llama_index.core.schema import QueryBundle
        from llama_index.core.vector_stores import ExactMatchFilter, MetadataFilters
        retriever = self.index.as_retriever(similarity_top_k=k, filters=MetadataFilters(filters=[ExactMatchFilter(key="lang", value=lang)]))
        hits = retriever.retrieve(QueryBundle(query_str="", embedding=vec.tolist()))
        return [(int(h.node.metadata["i"]), float(h.score)) for h in hits]


def make_store(kind: str, dim: int, embedder=None):
    if kind == "chroma":
        return ChromaStore(dim)
    if kind == "llamaindex":
        return LlamaIndexStore(dim, embedder)
    return FaissStore(dim)


# ---------- BM25 ----------
class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.avg = sum(map(len, docs)) / max(1, len(docs))
        df = Counter(w for d in docs for w in set(d))
        n = len(docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}
        self.tf = [Counter(d) for d in docs]

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for d, tf in zip(self.docs, self.tf):
            s = 0.0
            for w in query:
                if w in tf:
                    f = tf[w]
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avg))
            out.append(s)
        return out


@dataclass
class Hit:
    text: str
    article: str
    title: str
    lang: str
    score: float          # cosine similarity of the passage to the question
    rank_score: float = 0.0
    extra: dict = field(default_factory=dict)


class Retriever:
    """Each help article is split into sentences; each sentence is a passage with its article and language."""

    def __init__(self, store: str | None = None, embedder=None):
        self.embedder = embedder or make_embedder()
        self.passages: list[dict] = []
        for art in HELP:
            for lang in ("en", "ur"):
                for s in sentences(art[lang]):
                    s = s[:-1] + "." if s.endswith(";") else s
                    self.passages.append({"text": s, "article": art["id"], "title": art["title"][lang], "lang": lang,
                                          "index_text": f"{art['title'][lang]}: {s}"})   # the title helps both searches
        self.vecs = self.embedder.embed([p["index_text"] for p in self.passages])
        self.store = make_store(store or os.getenv("VECTOR_STORE", "faiss"), self.vecs.shape[1], self.embedder)
        self.store.add(self.vecs, self.passages)
        self.bm25 = BM25([tokens(p["index_text"]) for p in self.passages])

    def article_sentences(self, article: str, lang: str) -> list[str]:
        return [p["text"] for p in self.passages if p["article"] == article and p["lang"] == lang]

    def article_title(self, article: str, lang: str) -> str:
        return next(p["title"] for p in self.passages if p["article"] == article and p["lang"] == lang)

    def search(self, query: str, lang: str = "en", k: int = 3) -> list[Hit]:
        lang = "ur" if lang == "ur" else "en"
        query = expand(query)
        qv = self.embedder.embed([query])[0]
        dense = self.store.search(qv, 10, lang)
        bm = self.bm25.scores(tokens(query))
        sparse = sorted((i for i, p in enumerate(self.passages) if p["lang"] == lang and bm[i] > 0), key=lambda i: -bm[i])[:10]
        fused: dict[int, float] = {}
        for rank, (i, _) in enumerate(dense):
            fused[i] = fused.get(i, 0) + 1 / (60 + rank)
        for rank, i in enumerate(sparse):
            fused[i] = fused.get(i, 0) + 1 / (60 + rank)
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        cos = self.vecs[best] @ qv if best else []
        return [Hit(self.passages[i]["text"], self.passages[i]["article"], self.passages[i]["title"], lang, float(c), fused[i],
                    {"bm25": round(bm[i], 3)}) for i, c in zip(best, cos)]
