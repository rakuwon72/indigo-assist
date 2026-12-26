"""Layers 2, 4 and 5: hybrid search, the bounded corrective loop, and context assembly."""
import asyncio, difflib, json, math, re, sqlite3, time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from enum import StrEnum
import numpy as np
from . import config, ingest, models

# Guide 4.3: applied to the keyword branch only.
GLOSSARY = {
    "pnr": "booking reference", "umnr": "unaccompanied minor flying solo", "wchr": "wheelchair", "poc": "portable oxygen concentrator",
    "vape": "e-cigarettes smoking", "luggage": "baggage bag", "saman": "baggage bag", "samaan": "baggage bag", "suitcase": "check-in baggage",
    "kitna": "fee inr", "kitne": "fee inr", "paisa": "refund inr", "paise": "refund inr", "wapas": "refund", "late": "delay delayed",
    "khana": "food meal snack", "bachcha": "child infant minor", "bachche": "children infants minor", "bacha": "child infant minor",
    "akela": "alone unaccompanied minor", "akele": "alone unaccompanied minor", "sharab": "alcohol", "daru": "alcohol",
    "kutta": "dog pets", "hotel": "hotel accommodation", "mua": "compensation", "muavza": "compensation", "ticket": "ticket booking",
    "dgca": "passenger rights delay", "points": "bluchips", "miles": "bluchips", "surname": "last name surname", "reschedule": "change fee",
    "postpone": "change fee", "overbooked": "denied boarding", "overbooking": "denied boarding", "pregnant": "pregnancy", "phone": "contact phone",
}
STOP = set("a an the is are do does i my me can to of in on for with and or what how much when will be it if from at".split())


class Exit(StrEnum):
    SUFFICIENT = "sufficient"
    INSUFFICIENT = "insufficient"            # some parts of the question found, some not
    BUDGET_EXHAUSTED = "budget_exhausted"
    NO_EVIDENCE = "no_evidence"


@dataclass
class Evidence:
    exit: Exit
    chunks: list = field(default_factory=list)
    uncovered: list = field(default_factory=list)
    trace: dict = field(default_factory=dict)


def tokens(text):
    out = []
    for t in re.findall(r"\w+", text.lower()):
        if t not in STOP:
            out.append(t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t)
    return out


def rrf(rankings, k=60):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, cid in enumerate(ranking, 1):
            scores[cid] += 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


class Index:
    def __init__(self, path=None, acl=("public",)):
        path = path or ingest.current()
        if not path or not path.exists():
            raise RuntimeError("Search index is missing. Run: python -m app.ingest")
        db = sqlite3.connect(path)
        # Status and access filters are part of the query itself, so other rows are never candidates.
        rows = db.execute(f"select chunk_id, section_key, text, meta, vector from chunks where status='active' and acl in ({','.join('?'*len(acl))})", acl).fetchall()
        db.close()
        self.path, self.chunks = path, {}
        for cid, key, text, meta, _ in rows:
            m = json.loads(meta)
            if m["effective_to"] is None:
                self.chunks[cid] = dict(id=cid, key=key, text=text, **m)
        self.ids = [r[0] for r in rows if r[0] in self.chunks]
        self.vecs = np.stack([np.frombuffer(r[4], "float32") for r in rows if r[0] in self.chunks]) if self.ids else np.zeros((0, 1))
        self.tf = {i: Counter(tokens(self.passage(i) + " " + self.chunks[i]["heading_path"][1])) for i in self.ids}   # headings count twice
        self.df = Counter(t for c in self.tf.values() for t in c)
        self.avg = sum(sum(c.values()) for c in self.tf.values()) / max(1, len(self.tf))

    def passage(self, cid):
        c = self.chunks[cid]
        return f"{c['title']}: {c['heading_path'][1]}. {c['text']}"

    def dense(self, q, k):
        sims = self.vecs @ models.embed([q], "query")[0]
        return [self.ids[i] for i in np.argsort(-sims)[:k]]

    def sparse(self, q, k):
        words = []
        for t in re.findall(r"\w+", q.lower()):
            words += tokens(t) + tokens(GLOSSARY.get(t, ""))
        scores, n = Counter(), len(self.ids)
        for w in dict.fromkeys(words):
            if w not in self.df and len(w) > 4 and w.isascii():         # typo: closest known word
                w = next(iter(difflib.get_close_matches(w, self.df, 1, 0.82)), w)
            if w not in self.df:
                continue
            idf = math.log(1 + (n - self.df[w] + .5) / (self.df[w] + .5))
            for i, c in self.tf.items():
                if c[w]:
                    scores[i] += idf * c[w] * 2.5 / (c[w] + 1.5 * (.25 + .75 * sum(c.values()) / self.avg))
        return [i for i, _ in scores.most_common(k)]

    def hybrid(self, q, k=config.CANDIDATES, mode="hybrid"):
        rankings = []
        if mode != "sparse": rankings.append(self.dense(q, k))
        if mode != "dense": rankings.append(self.sparse(q, k))
        return rrf(rankings)[:k]


async def retrieve(index, queries, original="", grade=None, max_steps=config.MAX_STEPS):
    """queries: standalone English sub-questions. original: the customer's own words, searched as
    well so a Hindi or Hinglish question is not reduced to its translation.

    grade({question: [candidates]}) -> {question: {"relevant": [ids], "ambiguous": [ids], "retry": [phrasings]}}
    It is the corrective-RAG step. Without it (Claude unavailable) the fused order is used and marked degraded.
    """
    start = time.monotonic()
    queries = [q for q in dict.fromkeys(queries) if q.strip()][:3] or [original]
    if not index.ids:
        return Evidence(Exit.NO_EVIDENCE, uncovered=queries, trace={"error": "empty index"})
    relevant, maybe = {q: [] for q in queries}, {q: [] for q in queries}
    plan = {q: [q] for q in queries}
    if original and len(queries) == 1:
        plan[queries[0]] = list(dict.fromkeys([queries[0], original]))
    steps, seen, exit_, degraded = [], {q: set() for q in queries}, Exit.BUDGET_EXHAUSTED, False
    per_query = max(6, config.CANDIDATES // len(queries))
    for step in range(max_steps):
        asked = {}
        for q, phrasings in plan.items():
            ranked = rrf([await asyncio.to_thread(index.hybrid, p) for p in phrasings])[:per_query]
            fresh = [i for i in ranked if i not in seen[q]]
            seen[q].update(fresh)
            if fresh: asked[q] = fresh
        verdict = {}
        if grade and asked:
            try: verdict = await grade({q: [dict(id=i, text=index.passage(i)) for i in ids] for q, ids in asked.items()})
            except Exception as e: steps.append({"grade_error": type(e).__name__})
        if asked and not verdict:
            degraded = True
            for q, ids in asked.items(): relevant[q] += ids[:3]
        for q, v in verdict.items():
            if q in relevant:
                relevant[q] += [i for i in v["relevant"] if i in asked.get(q, ())]
                maybe[q] += [i for i in v["ambiguous"] if i in asked.get(q, ())]
        steps.append(dict(step=step, searched=plan, relevant={q: [index.chunks[i]["key"] for i in relevant[q]] for q in asked}))
        missing = [q for q in queries if not relevant[q]]
        if not missing:
            exit_ = Exit.SUFFICIENT; break
        plan = {q: verdict.get(q, {}).get("retry", [])[:2] for q in missing}
        plan = {q: p for q, p in plan.items() if p}
        if not plan or (step and not any(maybe.values()) and len(missing) == len(queries)):
            exit_ = Exit.INSUFFICIENT; break          # nothing new to try: stop, do not spiral
        if time.monotonic() - start > config.DEADLINE_S:
            break
    missing = [q for q in queries if not relevant[q]]
    if missing and len(missing) == len(queries) and not any(maybe.values()):
        exit_ = Exit.NO_EVIDENCE
    elif missing and exit_ != Exit.BUDGET_EXHAUSTED:
        exit_ = Exit.INSUFFICIENT

    # Assembly: round-robin so every sub-question keeps its best sections, ambiguous ones only to fill a gap.
    lists = [relevant[q] or maybe[q][:2] for q in queries]
    ids = list(dict.fromkeys(l[n] for n in range(max(map(len, lists), default=0)) for l in lists if n < len(l)))[:config.KEEP]
    chunks, used = [], 0
    for i in ids:
        if used + len(index.chunks[i]["text"]) > config.MAX_CONTEXT_CHARS: break
        used += len(index.chunks[i]["text"]); chunks.append(index.chunks[i])
    if len(chunks) > 2: chunks = [chunks[0], *chunks[2:], chunks[1]]      # strongest first and last
    return Evidence(exit_, chunks, missing, dict(steps=steps, exit=str(exit_), degraded=degraded, ms=round(1000 * (time.monotonic() - start))))
