from fastapi import FastAPI, Request
import time

app = FastAPI(title="Reports service")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    ms = (time.time() - start) * 1000
    print(f"[reports] {request.method} {request.url.path} {response.status_code} {ms:.1f}ms")
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/reports/orders")
def reports_orders():
    # Простой отчёт: сервис доступен и отвечает JSON
    return {"report": "orders", "count": 0}


@app.post("/notify")
def notify(payload: dict):
    tag = payload.get("tag", "")
    print(f"[notifier] event tag={tag}")
    return {"status": "ok", "tag": tag}