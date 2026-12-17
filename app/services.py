"""Externe Dienste: Cloudflare (Embeddings, Reranker), Qdrant, Groq."""
import json, time, uuid
import httpx
from qdrant_client import QdrantClient, models as m
from . import config as c, rag

http = httpx.Client(timeout=60)
_db = None

def cloudflare(model, body):
    r = http.post(f"https://api.cloudflare.com/client/v4/accounts/{c.CF_ACCOUNT}/ai/run/{model}",
                  headers={"Authorization": f"Bearer {c.CF_TOKEN}"}, json=body)
    r.raise_for_status()
    return r.json()["result"]

def embed(texts):
    out = []
    for i in range(0, len(texts), 50):
        out += cloudflare("@cf/baai/bge-m3", {"text": texts[i:i+50]})["data"]
    return out

def db():
    global _db
    if _db is None:
        q = QdrantClient(url=c.QDRANT_URL, api_key=c.QDRANT_KEY)
        if not q.collection_exists(c.COLLECTION):
            q.create_collection(c.COLLECTION,
                vectors_config={"dense": m.VectorParams(size=1024, distance=m.Distance.COSINE)},
                sparse_vectors_config={"sparse": m.SparseVectorParams(modifier=m.Modifier.IDF)})
            q.create_payload_index(c.COLLECTION, "session", m.PayloadSchemaType.KEYWORD)
            q.create_payload_index(c.COLLECTION, "ts", m.PayloadSchemaType.FLOAT)
        _db = q
    return _db

def users():
    q = db()
    if not q.collection_exists(c.USERS):
        q.create_collection(c.USERS, vectors_config={})
    return q

def user_id(email):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "sanad:" + email))

def get_user(email):
    res = users().retrieve(c.USERS, ids=[user_id(email)])
    return res[0].payload if res else None

def add_user(email, pw_hash):
    users().upsert(c.USERS, [m.PointStruct(id=user_id(email), vector={},
        payload={"email": email, "pw": pw_hash, "created": time.time()})])

def notify_new_user(email):
    if not (c.RESEND_KEY and c.NOTIFY_EMAIL):
        return
    r = http.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {c.RESEND_KEY}"},
        json={"from": "Sanad <onboarding@resend.dev>", "to": [c.NOTIFY_EMAIL],
              "subject": "Sanad: neuer Nutzer", "text": f"Neue Registrierung: {email}"})
    if r.is_error:
        raise RuntimeError(f"Resend {r.status_code}: {r.text}")

def only(session):
    return m.Filter(must=[m.FieldCondition(key="session", match=m.MatchValue(value=session))])

def index(session, chunks):
    vecs = embed([x["text"] for x in chunks])
    pts = []
    for ch, v in zip(chunks, vecs):
        idx, val = rag.sparse(ch["text"])
        pts.append(m.PointStruct(id=str(uuid.uuid4()),
            vector={"dense": v, "sparse": m.SparseVector(indices=idx, values=val)},
            payload={**ch, "session": session, "ts": time.time()}))
    for i in range(0, len(pts), 100):
        db().upsert(c.COLLECTION, pts[i:i+100])

def search(session, query, mode="rerank", k=5):
    """mode: dense | hybrid | rerank"""
    flt, dense = only(session), embed([query])[0]
    if mode == "dense":
        res = db().query_points(c.COLLECTION, query=dense, using="dense", query_filter=flt, limit=k)
    else:
        idx, val = rag.sparse(query)
        res = db().query_points(c.COLLECTION, prefetch=[
                m.Prefetch(query=dense, using="dense", filter=flt, limit=20),
                m.Prefetch(query=m.SparseVector(indices=idx, values=val), using="sparse", filter=flt, limit=20)],
            query=m.FusionQuery(fusion=m.Fusion.RRF), limit=20 if mode == "rerank" else k)
    hits = [{**p.payload, "score": round(p.score, 3)} for p in res.points]
    if mode == "rerank" and hits:
        ranked = cloudflare("@cf/baai/bge-reranker-base",
            {"query": query, "contexts": [{"text": h["text"]} for h in hits], "top_k": k})["response"]
        hits = [{**hits[r["id"]], "score": round(r["score"], 3)} for r in ranked[:k]]
    return hits

def delete(flt):
    db().delete(c.COLLECTION, points_selector=m.FilterSelector(filter=flt))

def purge():
    delete(m.Filter(must=[m.FieldCondition(key="ts", range=m.Range(lt=time.time() - c.TTL))]))

def llm(messages, model, stream):
    return http.build_request("POST", "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {c.GROQ_KEY}"},
        json={"model": model, "messages": messages, "stream": stream,
              "reasoning_effort": "low", "max_completion_tokens": 900})

def stream_answer(messages):
    """Liefert (model, token); wechselt das Modell bei 429/5xx."""
    for model in c.MODELS:
        r = http.send(llm(messages, model, True), stream=True)
        try:
            if r.status_code == 429 or r.status_code >= 500:
                continue
            r.raise_for_status()
            for line in r.iter_lines():
                if line.startswith("data: ") and line != "data: [DONE]":
                    ch = json.loads(line[6:]).get("choices")
                    if ch and ch[0]["delta"].get("content"):
                        yield model, ch[0]["delta"]["content"]
            return
        finally:
            r.close()
    raise RuntimeError("Das kostenlose LLM-Limit ist gerade erschöpft. Bitte später erneut versuchen.")

def standalone(question, history):
    if not history:
        return question
    msgs = [{"role": "system", "content": "Rewrite the last question so it is understandable without the chat. Same language. Output only the question."},
            {"role": "user", "content": json.dumps({"chat": history[-4:], "question": question}, ensure_ascii=False)}]
    try:
        r = http.send(llm(msgs, c.MODELS[1], False))
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip() or question
    except Exception:
        return question
