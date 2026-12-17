import asyncio, json, logging, os, time, uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import config as c, rag, services as s

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("uaa")

async def cleaner():
    while True:
        try:
            await asyncio.to_thread(s.purge)
        except Exception:
            log.exception("purge failed")
        await asyncio.sleep(600)

@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(cleaner())
    yield
    task.cancel()

app = FastAPI(title="Sanad", lifespan=lifespan)
app.add_middleware(CORSMiddleware,
    allow_origins=[o for o in [os.getenv("ALLOWED_ORIGIN", "").rstrip("/")] if o],
    allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])
calls = defaultdict(deque)

def limit(req: Request):
    ip = req.headers.get("x-forwarded-for", req.client.host).split(",")[0].strip()
    for key, maximum in ((ip, 10), ("global", 30)):
        q, now = calls[key], time.time()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= maximum:
            raise HTTPException(429, "Zu viele Anfragen. Bitte eine Minute warten.")
        q.append(now)

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/ready")
def ready():
    return {"points": s.db().count(c.COLLECTION).count}

@app.post("/sessions/{sid}/documents")
def upload(sid: uuid.UUID, request: Request, files: list[UploadFile] = File(...)):
    limit(request)
    if len(files) > c.MAX_FILES:
        raise HTTPException(400, f"Maximal {c.MAX_FILES} Dateien.")
    chunks, pages = [], 0
    for f in files:
        data = f.file.read(c.MAX_BYTES + 1)
        if len(data) > c.MAX_BYTES or not data.startswith(b"%PDF"):
            raise HTTPException(400, f"{f.filename}: nur PDF bis 10 MB.")
        try:
            text = rag.read_pdf(data)
        except Exception:
            raise HTTPException(400, f"{f.filename}: PDF nicht lesbar oder geschützt.")
        pages += len(text)
        if pages > c.MAX_PAGES:
            raise HTTPException(400, f"Maximal {c.MAX_PAGES} Seiten insgesamt.")
        chunks += rag.chunk(text, f.filename)
    if not chunks:
        raise HTTPException(400, "Kein Text gefunden. Scans werden noch nicht unterstützt.")
    s.delete(s.only(str(sid)))
    s.index(str(sid), chunks)
    return {"pages": pages, "chunks": len(chunks)}

class Question(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    history: list[dict] = Field(default=[], max_length=8)

@app.post("/sessions/{sid}/chat")
def chat(sid: uuid.UUID, body: Question, request: Request):
    limit(request)
    def events():
        def line(**kw):
            return json.dumps(kw, ensure_ascii=False) + "\n"
        try:
            t0 = time.time()
            history = [{"role": str(h.get("role")), "content": str(h.get("content"))[:500]} for h in body.history]
            query = s.standalone(body.question, history)
            hits = s.search(str(sid), query)
            t1 = time.time()
            if not hits:
                yield line(type="error", message="Keine Dokumente in dieser Sitzung. Bitte erneut hochladen.")
                return
            yield line(type="sources", query=query, sources=hits)
            model = None
            for model, token in s.stream_answer(rag.prompt(query, hits)):
                yield line(type="token", text=token)
            yield line(type="done", model=model, retrieval_s=round(t1-t0, 2), llm_s=round(time.time()-t1, 2))
        except RuntimeError as e:
            yield line(type="error", message=str(e))
        except Exception:
            log.exception("chat failed")
            yield line(type="error", message="Interner Fehler. Bitte erneut versuchen.")
    return StreamingResponse(events(), media_type="application/x-ndjson")

@app.delete("/sessions/{sid}")
def remove(sid: uuid.UUID):
    s.delete(s.only(str(sid)))
    return {"deleted": True}

app.mount("/", StaticFiles(directory="static", html=True), name="static")
