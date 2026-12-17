"""Recall@k und MRR je Suchmodus:  python -m eval.run datei.pdf testset.jsonl [k]"""
import json, sys, uuid
from app import rag, services as s
pdf, tests, k = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1
sid = str(uuid.uuid4())
s.index(sid, rag.chunk(rag.read_pdf(open(pdf, "rb").read()), pdf))
cases = [json.loads(l) for l in open(tests, encoding="utf-8")]
try:
    for mode in ("dense", "hybrid", "rerank"):
        hit = mrr = 0
        for t in cases:
            pages = [h["page"] for h in s.search(sid, t["q"], mode, k)]
            if t["page"] in pages:
                hit += 1
                mrr += 1 / (pages.index(t["page"]) + 1)
        print(f"{mode:7} recall@{k}={hit/len(cases):.2f} mrr={mrr/len(cases):.2f}")
finally:
    s.delete(s.only(sid))
