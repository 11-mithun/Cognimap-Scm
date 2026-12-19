"""Retrieval over pack knowledge (company profile, policy rules, model cards, suppliers, alerts) + semantic cache.
TF-IDF (sklearn) is the default encoder; EMBEDDER=minilm|auto switches to sentence-transformers + FAISS (services/embed.py) and falls back to TF-IDF when the weights are not available."""
from __future__ import annotations
import logging
import re
from dataclasses import dataclass
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from ml import data as D
from services import embed
from services.business import jl


@dataclass
class Doc:
    id: str
    title: str
    text: str


log = logging.getLogger("rag")
_index: dict[tuple, tuple] = {}


class _TfidfIndex:
    """Default encoder: TF-IDF (1-2 grams) fitted on the pack's documents; no model, no download."""
    kind, min_score = "tfidf", 0.08

    def __init__(self, texts: list[str]):
        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english").fit(texts)
        self.X = self.vec.transform(texts)

    def search(self, q: str, k: int) -> list[tuple[int, float]]:
        sims = (self.X @ self.vec.transform([q]).T).toarray().ravel()
        return [(int(i), float(sims[i])) for i in np.argsort(-sims)[:k]]


class _DenseIndex:
    """Optional encoder: sentence embeddings (MiniLM) in a FAISS / numpy inner-product index, see services/embed.py."""
    kind, min_score = "dense", 0.25

    def __init__(self, texts: list[str], enc):
        self.enc, self.ix = enc, embed.VectorIndex(enc.encode(texts))

    def search(self, q: str, k: int) -> list[tuple[int, float]]:
        scores, ids = self.ix.search(self.enc.encode([q]), k)
        return [(int(i), float(sc)) for i, sc in zip(ids, scores)]


def corpus(pid: int) -> list[Doc]:
    docs: list[Doc] = []
    p = D.q("select display_name, sector, size, config from packs where id=:i", i=pid).iloc[0]
    cfg = jl(p.config)
    docs.append(Doc("pack", "Company pack", f"{p.display_name}. Sector {p.sector}. Products: {', '.join(cfg.get('products', []))}. Policy schemes in scope: {', '.join(cfg.get('policy_refs', []))}. Data is synthetic, modelled on public information."))
    for r in D.q("select scheme, clause, metric, threshold, source_doc, version, needs_review from compliance_rules where pack_id=:p or pack_id is null", p=pid).itertuples():
        docs.append(Doc(f"rule:{r.scheme}:{r.clause[:20]}", f"Policy {r.scheme}", f"{r.scheme} clause '{r.clause}': {r.metric} threshold {r.threshold}. Source: {r.source_doc} ({r.version}). {'Needs review against the official text.' if r.needs_review else ''}"))
    for m in D.q("select name, version, metrics from model_registry where pack_id=:p and status='active'", p=pid).itertuples():
        mt = jl(m.metrics); g = mt.get("gate", {})
        docs.append(Doc(f"model:{m.name}", f"Model {m.name}", f"Model {m.name} version {m.version}. Gate {'passed' if g.get('passed') else 'not passed'}: {g.get('rule', mt.get('skipped', ''))}. Trained on synthetic data. Metrics: " + ", ".join(f"{k}={v:.3f}" for k, v in mt.items() if isinstance(v, float))))
    for s in D.q("select s.id, s.name, s.tier, s.category, s.indigenous_pct, s.financial_proxy, s.broker_flag, l.name loc from suppliers s left join locations l on l.id=s.location_id where s.pack_id=:p and s.tier=1", p=pid).itertuples():
        docs.append(Doc(f"supplier:{s.id}", s.name, f"Tier-{s.tier} supplier {s.name}, category {s.category}, located at {s.loc}. Indigenous content {s.indigenous_pct:.0f}%, financial health proxy {s.financial_proxy:.2f}{', broker-flagged' if s.broker_flag else ''}."))
    for a in D.q("select id, severity, title, body, suggested_action from alerts where pack_id=:p and status='open' limit 30", p=pid).itertuples():
        docs.append(Doc(f"alert:{a.id}", f"Alert ({a.severity})", f"{a.title}. {a.body}. Suggested: {a.suggested_action}"))
    for c in D.q("select category, count(*) n, avg(criticality) c from parts where pack_id=:p group by category", p=pid).itertuples():
        docs.append(Doc(f"cat:{c.category}", f"Category {c.category}", f"Part category {c.category} has {c.n} parts with average criticality {c.c:.2f}."))
    return docs


def _stamp(pid: int) -> tuple:
    return (pid, D.q("select max(id) m from risk_scores where pack_id=:p", p=pid).m[0], D.q("select count(*) n from alerts where pack_id=:p", p=pid).n[0], D.q("select max(id) m from model_registry where pack_id=:p", p=pid).m[0])


def encoder_name() -> str:
    enc = embed.get_encoder()
    return enc.name if enc else "tfidf"


def _index_for(pid: int):
    enc = embed.get_encoder(); stamp = _stamp(pid) + (enc.name if enc else "tfidf",)
    if stamp not in _index:
        _index.clear()
        docs = corpus(pid); texts = [d.title + " " + d.text for d in docs]
        try:
            ix = _DenseIndex(texts, enc) if enc else _TfidfIndex(texts)
        except Exception as e:  # noqa: BLE001  a dense encoder that fails while encoding must not break retrieval
            log.warning("dense index failed (%s: %s); using TF-IDF", type(e).__name__, str(e)[:120])
            ix = _TfidfIndex(texts)
        _index[stamp] = (docs, ix)
    return _index[stamp]


INJECT = re.compile(r"(ignore (all|previous|prior)|disregard|system prompt|you are now|assistant:|system:)", re.I)


def retrieve(pid: int, query: str, k: int = 4, min_score: float | None = None) -> list[dict]:
    docs, ix = _index_for(pid)
    floor = ix.min_score if min_score is None else min_score
    out = []
    for i, sc in ix.search(query, k):
        if sc >= floor:
            out.append({"id": docs[i].id, "title": docs[i].title, "score": sc, "text": "\n".join(l for l in docs[i].text.splitlines() if not INJECT.search(l))[:500]})
    return out


class SemanticCache:
    """Cosine-similarity cache keyed by pack + data version; paraphrases of a recent question reuse its answer (stateless hashing encoder)."""
    def __init__(self, cap=100, thr=0.8):
        from sklearn.feature_extraction.text import HashingVectorizer
        self.hv = HashingVectorizer(n_features=2 ** 14, ngram_range=(1, 2), stop_words="english", alternate_sign=False, norm="l2")
        self.cap, self.thr, self.items = cap, thr, []

    def get(self, pid: int, ver: str, q: str):
        a = self.hv.transform([q])
        for (p, v, vec, ans) in self.items:
            if p == pid and v == ver and (a @ vec.T).toarray()[0, 0] >= self.thr:
                return ans
        return None

    def put(self, pid: int, ver: str, q: str, ans):
        self.items = (self.items + [(pid, ver, self.hv.transform([q]), ans)])[-self.cap:]
