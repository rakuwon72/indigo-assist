"""Local web server: chat page, simulated payment page and agent console. Listens on this computer only."""
import asyncio, json, os, re, statistics
from collections import Counter, defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from . import airline, config, ingest, models, store
from .assistant import Assistant
from .llm import LLM

STATIC = Path(__file__).parent / "static"
Sid = Field(pattern=r"^[0-9a-f-]{36}$")
bot, locks = None, defaultdict(asyncio.Lock)


@asynccontextmanager
async def lifespan(_):
    global bot
    if not ingest.current(): await asyncio.to_thread(ingest.build)
    cap = os.getenv("SPEND_CAP_USD")
    bot = Assistant(LLM(float(cap) if cap else None))
    await asyncio.to_thread(models.embed, ["warm up"], "query")
    yield

app = FastAPI(title="Indigo Assist demo", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Chat(BaseModel):
    session: str = Sid
    text: str = Field(min_length=1, max_length=4000, pattern=r"\S")
class Act(BaseModel):
    session: str = Sid
    action: str = Field(pattern="^(confirm|otp|resend|decline|human|back)$")
    action_id: str = Field("", max_length=64)
    code: str = Field("", max_length=12)
class Rate(BaseModel):
    session: str = Sid
    turn: int
    score: int = Field(ge=-1, le=1)
class Pass(BaseModel):
    session: str = Sid
    pnr: str = Field(max_length=6)
class Pay(BaseModel):
    success: bool


def sse(session, events):
    async def run():
        async with locks[session]:                       # one turn at a time per customer
            try:
                async for ev, data in events: yield f"data: {json.dumps([ev, data], ensure_ascii=False)}\n\n"
            except Exception as e:
                print(f"turn failed: {type(e).__name__}: {e}")
                yield f"data: {json.dumps(['error', 'Something went wrong on our side. Nothing is confirmed unless you see a reference. Please try again.'])}\n\n"
    return StreamingResponse(run(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


page = lambda name: FileResponse(STATIC / name, headers={"Cache-Control": "no-store"})
@app.get("/")
def home(): return page("index.html")
@app.get("/console")
def console(): return page("console.html")
@app.get("/pay/{token}")
def pay(token: str): return page("pay.html")


@app.post("/api/chat")
async def chat(b: Chat): return sse(b.session, bot.chat(b.session, b.text))


@app.post("/api/act")
async def act(b: Act):
    f = {"confirm": lambda: bot.confirm(b.session, b.action_id), "otp": lambda: bot.otp(b.session, b.action_id, b.code), "resend": lambda: bot.resend(b.session, b.action_id), "decline": lambda: bot.decline(b.session, b.action_id), "human": lambda: bot.human(b.session), "back": lambda: bot.back_to_bot(b.session)}
    return sse(b.session, f[b.action]())


@app.post("/api/history")
def history(b: Pass):
    s = store.load(b.session)
    p = s["pending"] or {}
    rows = store.query("select turn, role, text, extra from messages where session=? order by rowid", (b.session,))
    return dict(messages=[dict(r, extra=json.loads(r["extra"])) for r in rows], mode=s["mode"], pending=p.get("id") if not p.get("otp") else None, otp=p.get("id") if p.get("otp") else None)


@app.post("/api/rate")
def rate(b: Rate): store.rate(b.session, b.turn, b.score); return {"ok": True}


@app.post("/api/boarding-pass")
def boarding_pass(b: Pass):
    if b.pnr not in store.load(b.session)["verified"]: raise HTTPException(403, "This booking is not verified in this chat.")
    v = airline.get_booking(b.pnr)
    if v["status"] != "Checked-in": raise HTTPException(409, "This booking is not checked in.")
    return v


@app.get("/api/pay/{token}")
def pay_details(token: str):
    with airline.db() as c: p = c.execute("select * from payments where token=?", (token,)).fetchone()
    if not p: raise HTTPException(404, "This payment link is not valid.")
    q = json.loads(p["payload"]); return dict(title=q["title"], lines=q["lines"], amount=airline.money(p["amount"]), status=p["status"])


@app.post("/api/pay/{token}")
async def settle(token: str, b: Pay):
    try: r = airline.settle_payment(token, b.success)
    except airline.Problem as e: raise HTTPException(404, str(e))
    message = r["message"]
    if r["message"] != "This payment was already processed." and r["status"] != "replaced":
        async with locks[r["session"]]: message = bot.payment_result(r["session"], r)
    return dict(status=r["status"], message=message)


@app.post("/api/reindex")
async def reindex(request: Request):
    """Policy text can change without a code release: edit knowledge_base/, then press the button."""
    if request.headers.get("content-type") != "application/json": raise HTTPException(415)
    try: report = await asyncio.to_thread(ingest.build)
    except RuntimeError as e: return JSONResponse({"error": str(e)}, 409)
    bot.reload_index(); return report


@app.post("/api/case/{ref}/close")
async def close_case(ref: str, request: Request):
    if request.headers.get("content-type") != "application/json": raise HTTPException(415)
    with airline.db() as c: c.execute("update cases set status='closed' where ref=?", (ref,))
    return {"ok": True}


@app.get("/api/console")
def console_data():
    traces = [json.loads(r["data"]) | dict(session=r["session"], turn=r["turn"], at=r["at"]) for r in store.query("select * from traces order by rowid desc limit 1000")]
    states = [json.loads(r["state"]) for r in store.query("select state from sessions")]
    states = [s for s in states if s["turn"]]
    trans, ratings = [s for s in states if s["transactional"]], store.query("select score from ratings where score<>0")
    def pct(xs, p): return round(statistics.quantiles(xs, n=100, method="inclusive")[p - 1]) if len(xs) > 1 else (xs[0] if xs else None)
    answered = [t for t in traces if t.get("verdict") or t.get("gate")]
    info, act_ = [t["ms"] for t in traces if t.get("verdict") and not t["tools"]], [t["ms"] for t in traces if t.get("verdict") and t["tools"]]
    share = lambda n, d: f"{round(100 * n / d)}% ({n} of {d})" if d else "no data yet"
    with airline.db() as c:
        cases = [dict(r, detail=json.loads(r["detail"])) for r in c.execute("select * from cases order by rowid desc limit 100")]
        audit = [dict(r) for r in c.execute("select action_id, kind, pnr, confirmation, at from audit order by rowid desc limit 50")]
        codes = [dict(r, sent_to=airline.hidden(r["email"], r["phone"])) for r in c.execute("select kind, pnr, email, phone, status, sends, sent_at from otps order by rowid desc limit 50")]
    codes = [{k: v for k, v in r.items() if k not in ("email", "phone")} for r in codes]
    return dict(
        primary={"Task completion (sessions that asked for an action and finished one)": share(sum(s["completed"] > 0 for s in trans), len(trans)), "Customer rating (thumbs up)": share(sum(r["score"] > 0 for r in ratings), len(ratings))},
        secondary={"Sessions": len(states), "Handled without a human": share(sum(not s["handover_ref"] for s in states), len(states)), "Answers refused for lack of evidence": share(sum(str(t.get("verdict", "")).startswith("refused") for t in traces), len(answered)),
                   "Drafts rejected by the checker": sum(len(t.get("rejected", [])) for t in traces), "First words, 95th percentile (target 2,000 ms)": pct([t["first_ms"] for t in traces if "first_ms" in t], 95),
                   "Policy answers, 95th percentile (target 5,000 ms)": pct(info, 95), "Answers using live data, 95th percentile (target 8,000 ms)": pct(act_, 95), "Claude spend so far": f"${bot.llm.spent:.4f}"},
        exits=Counter(t["retrieval"]["exit"] for t in traces if "retrieval" in t), intents=Counter(t["understood"]["intent"] for t in traces if "understood" in t), cases=cases, audit=audit, codes=codes, traces=traces[:50], model=config.MODEL, index=bot.index.path.name)
