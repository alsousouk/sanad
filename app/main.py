import asyncio, json, logging, os, re, time, uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import auth, config as c, rag, services as s

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("uaa")

async def cleaner():
    while True:
        try:
            await asyncio.to_thread(s.purge)
        except Exception:
            log.exception("purge failed")
        await asyncio.sleep(60)

@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(cleaner())
    yield
    task.cancel()

app = FastAPI(title="Sanad", lifespan=lifespan)
app.add_middleware(CORSMiddleware,
    allow_origins=[o for o in [os.getenv("ALLOWED_ORIGIN", "").rstrip("/")] if o],
    allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization"])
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

def current_user(authorization: str = Header("")):
    uid = auth.read_token(authorization.removeprefix("Bearer "))
    if not uid:
        raise HTTPException(401, "Bitte anmelden.")
    return uid

class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

_ATOM = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
EMAIL_RE = re.compile(rf"(?=[^@]{{1,64}}@){_ATOM}(?:\.{_ATOM})*@(?:{_LABEL}\.)+[a-z]{{2,63}}")

def email_of(raw: str):
    email = raw.strip().lower()
    if not EMAIL_RE.fullmatch(email):
        raise HTTPException(400, "Ungültige E-Mail-Adresse.")
    return email

def notify(email):
    try:
        s.notify_new_user(email)
    except Exception:
        log.exception("notify failed")

@app.post("/auth/register")
def register(body: Credentials, request: Request, tasks: BackgroundTasks):
    limit(request)
    email = email_of(body.email)
    if s.get_user(email):
        raise HTTPException(409, "E-Mail ist bereits registriert.")
    s.add_user(email, auth.hash_pw(body.password))
    tasks.add_task(notify, email)
    return {"token": auth.make_token(s.user_id(email)), "email": email}

@app.post("/auth/login")
def login(body: Credentials, request: Request):
    limit(request)
    email = email_of(body.email)
    u = s.get_user(email)
    if not u or not auth.check_pw(body.password, u["pw"]):
        raise HTTPException(401, "E-Mail oder Passwort falsch.")
    return {"token": auth.make_token(s.user_id(email)), "email": email}

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/ready")
def ready():
    return {"points": s.db().count(c.COLLECTION).count}

@app.post("/sessions/{sid}/documents")
def upload(sid: uuid.UUID, request: Request, files: list[UploadFile] = File(...), uid: str = Depends(current_user)):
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
    s.delete(s.only(f"{uid}:{sid}"))
    s.index(f"{uid}:{sid}", chunks)
    return {"pages": pages, "chunks": len(chunks)}

class Question(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    history: list[dict] = Field(default=[], max_length=8)

@app.post("/sessions/{sid}/chat")
def chat(sid: uuid.UUID, body: Question, request: Request, uid: str = Depends(current_user)):
    limit(request)
    def events():
        def line(**kw):
            return json.dumps(kw, ensure_ascii=False) + "\n"
        try:
            t0 = time.time()
            history = [{"role": str(h.get("role")), "content": str(h.get("content"))[:500]} for h in body.history]
            query = s.standalone(body.question, history)
            hits = s.search(f"{uid}:{sid}", query)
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
def remove(sid: uuid.UUID, uid: str = Depends(current_user)):
    s.delete(s.only(f"{uid}:{sid}"))
    return {"deleted": True}

app.mount("/", StaticFiles(directory="static", html=True), name="static")
