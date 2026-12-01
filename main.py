"""FastAPI backend for HK Supermarket Price Watch (Live Consumer Council Open Data + Mobile PWA)."""
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import DB_PATH, get_conn, init_db, upsert_products_and_detect_changes
from .fetcher import OFFICIAL_JSON_URL, fetch_official_pricewatch
from .stores import STORES

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
SSE_SUBSCRIBERS: list[asyncio.Queue] = []


async def broadcast_event(event_type: str, payload: dict) -> None:
    msg = f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    dead: list[asyncio.Queue] = []
    for q in SSE_SUBSCRIBERS:
        try:
            q.put_nowait(msg)
        except Exception:
            dead.append(q)
    for q in dead:
        if q in SSE_SUBSCRIBERS:
            SSE_SUBSCRIBERS.remove(q)


async def sync_official_data() -> dict:
    items = await fetch_official_pricewatch()
    result = upsert_products_and_detect_changes(items, source="official")
    if result["changes"]:
        await broadcast_event("price_changes", {"changes": result["changes"][:20], "synced_at": result["synced_at"]})
    else:
        await broadcast_event("synced", {"synced": result["synced"], "synced_at": result["synced_at"]})
    return result


async def periodic_sync_loop() -> None:
    while True:
        try:
            await sync_official_data()
        except Exception as exc:
            print(f"[sync warning] Failed to fetch Consumer Council data: {exc}")
        await asyncio.sleep(1800)  # Refresh every 30 minutes


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(periodic_sync_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="港超市格價王 API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class PriceReportPayload(BaseModel):
    code: Optional[str] = None
    brand: str = Field("", max_length=80)
    name: str = Field(..., min_length=1, max_length=140)
    cat1: str = Field("街坊報價", max_length=60)
    supermarket_code: str = Field(..., min_length=2, max_length=30)
    price: float = Field(..., gt=0)
    offer: str = Field("", max_length=120)


@app.get("/api/health")
def health():
    with get_conn() as conn:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM sync_meta").fetchall()}
        total = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
    return {
        "status": "ok",
        "source": OFFICIAL_JSON_URL,
        "products_in_db": total,
        "last_sync": meta.get("last_sync"),
    }


@app.get("/api/stores")
def get_stores():
    return {"stores": list(STORES.values())}


@app.get("/api/categories")
def get_categories():
    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT cat1 FROM products ORDER BY cat1").fetchall()
    return {"categories": [r["cat1"] for r in rows if r["cat1"]]}


@app.get("/api/products")
def list_products(
    q: str = Query("", description="Search keyword"),
    stores: str = Query("", description="Comma-separated supermarket codes"),
    cat1: str = Query("", description="Category filter"),
    sort: str = Query("savings", description="savings | cheapest | name"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    selected = {s.strip().upper() for s in stores.split(",") if s.strip()} if stores else set(STORES.keys())
    with get_conn() as conn:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list = []
        if cat1:
            sql += " AND cat1 = ?"
            params.append(cat1)
        if q.strip():
            like = f"%{q.strip()}%"
            sql += " AND (name LIKE ? OR brand LIKE ? OR cat1 LIKE ? OR cat2 LIKE ?)"
            params.extend([like, like, like, like])
        rows = conn.execute(sql, params).fetchall()

    results = []
    for r in rows:
        all_prices: dict[str, float] = json.loads(r["prices_json"])
        all_offers: dict[str, str] = json.loads(r["offers_json"])
        filtered_prices = {k: v for k, v in all_prices.items() if k in selected}
        if not filtered_prices:
            continue
        sorted_entries = sorted(filtered_prices.items(), key=lambda kv: kv[1])
        cheapest_code, cheapest_price = sorted_entries[0]
        priciest_price = sorted_entries[-1][1]
        savings = round(priciest_price - cheapest_price, 2)
        savings_pct = round((savings / priciest_price) * 100) if priciest_price > 0 else 0

        results.append(
            {
                "code": r["code"],
                "brand": r["brand"],
                "name": r["name"],
                "cat1": r["cat1"],
                "cat2": r["cat2"],
                "prices": filtered_prices,
                "offers": {k: v for k, v in all_offers.items() if k in selected},
                "cheapest": {"supermarketCode": cheapest_code, "price": cheapest_price},
                "savings": savings,
                "savingsPct": savings_pct,
                "updatedAt": r["updated_at"],
            }
        )

    if sort == "cheapest":
        results.sort(key=lambda x: x["cheapest"]["price"])
    elif sort == "name":
        results.sort(key=lambda x: x["name"])
    else:
        results.sort(key=lambda x: (-x["savings"], x["cheapest"]["price"]))

    total = len(results)
    return {"total": total, "items": results[offset : offset + limit]}


@app.get("/api/changes")
def list_changes(limit: int = Query(30, ge=1, le=100)):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM price_changes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return {"changes": [dict(r) for r in rows]}


@app.post("/api/refresh")
async def manual_refresh():
    try:
        res = await sync_official_data()
        return {"ok": True, "synced": res["synced"], "new_changes": len(res["changes"]), "synced_at": res["synced_at"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"無法連接消委會開放數據：{exc}")


@app.post("/api/report")
async def submit_user_report(payload: PriceReportPayload):
    scode = payload.supermarket_code.strip().upper()
    if scode not in STORES:
        raise HTTPException(status_code=400, detail=f"不支援的超市代號：{scode}")
    code = payload.code or f"USER-{abs(hash(payload.brand + payload.name)) % 1000000}"
    item = {
        "code": code,
        "brand": payload.brand.strip(),
        "name": payload.name.strip(),
        "cat1": payload.cat1.strip() or "街坊報價",
        "prices": {scode: round(payload.price, 2)},
        "offers": {scode: payload.offer.strip()} if payload.offer.strip() else {},
    }
    res = upsert_products_and_detect_changes([item], source="user_report")
    await broadcast_event("user_report", {"item": item, "changes": res["changes"]})
    return {"ok": True, "code": code, "changes": res["changes"]}


@app.get("/api/stream")
async def price_stream():
    queue: asyncio.Queue = asyncio.Queue()
    SSE_SUBSCRIBERS.append(queue)

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            if queue in SSE_SUBSCRIBERS:
                SSE_SUBSCRIBERS.remove(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# Serve Mobile PWA Static Assets
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/manifest.json")
def manifest():
    return FileResponse(FRONTEND_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(FRONTEND_DIR / "sw.js", media_type="application/javascript")


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")
