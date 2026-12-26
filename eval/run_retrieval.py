"""Search quality on eval/golden_retrieval.jsonl. No Claude calls, so it is free to run.

python eval/run_retrieval.py              measure, and fail if worse than eval/retrieval_baseline.json
python eval/run_retrieval.py --reranker   also score the MiniLM cross-encoder that was tried and rejected
python eval/run_retrieval.py --accept     save the measured numbers as the new baseline
"""
import json, math, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import retrieval

rows = [r for r in map(json.loads, open(ROOT / "eval/golden_retrieval.jsonl", encoding="utf-8")) if r["expected"]]
ix = retrieval.Index()
MODES = ["dense", "sparse", "hybrid"] + ["reranker"] * ("--reranker" in sys.argv)
if "--reranker" in sys.argv:
    from sentence_transformers import CrossEncoder
    ce = CrossEncoder("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", device="cpu", max_length=256)


def ranked(q, mode):
    ids = ix.hybrid(q, 20, "hybrid" if mode == "reranker" else mode)
    if mode == "reranker":
        s = dict(zip(ids, ce.predict([(q, ix.passage(i)) for i in ids]))); ids = sorted(ids, key=s.get, reverse=True)
    return [ix.chunks[i]["key"] for i in ids]


def metrics(rs, mode):
    out = dict(recall12=0, hit1=0, ndcg5=0, ms=0)
    for r in rs:
        t = time.perf_counter(); got = ranked(r["query"], mode); out["ms"] += 1000 * (time.perf_counter() - t)
        exp = set(r["expected"]); found = exp & set(got[:12])
        out["recall12"] += len(found) / len(exp) if r["slice"] == "multi" else bool(found)
        out["hit1"] += bool(exp & set(got[:1]))
        need = exp if r["slice"] == "multi" else {next((g for g in got if g in exp), next(iter(exp)))}
        out["ndcg5"] += sum(1 / math.log2(n + 2) for n, g in enumerate(got[:5]) if g in need) / sum(1 / math.log2(n + 2) for n in range(len(need)))
    return {k: round(v / len(rs), 3) for k, v in out.items()}


ranked("warm up", "hybrid")
print(f"{len(rows)} labelled questions, raw wording, before Claude rewrites them")
result = {m: metrics(rows, m) for m in MODES}
for m, v in result.items(): print(f"{m:9}", v)
for s in dict.fromkeys(r["slice"] for r in rows): print(f"  hybrid / {s:16}", metrics([r for r in rows if r["slice"] == s], "hybrid"))
base = ROOT / "eval/retrieval_baseline.json"
if "--accept" in sys.argv: base.write_text(json.dumps(result, indent=1)); print("baseline saved")
elif base.exists():
    b = json.loads(base.read_text())["hybrid"]; worse = [m for m in ("recall12", "hit1", "ndcg5") if result["hybrid"][m] < b[m] - .03]
    print("REGRESSION: " + ", ".join(worse) if worse else "no regression against baseline"); sys.exit(bool(worse))
