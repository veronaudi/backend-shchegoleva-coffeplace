import os
import time
import httpx
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import bcrypt
from fastapi.responses import RedirectResponse
import redis

from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from fastapi import Response
import json as json_lib

load_dotenv()
from db import get_conn, init_db

app = FastAPI(title="Coffee Shop")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)

def cache_delete(key: str):
    try:
        redis_client.delete(key)
    except Exception:
        pass

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    ms = (time.time() - start) * 1000
    print(f"{request.method} {request.url.path} {response.status_code} {ms:.1f}ms")
    return response

security = HTTPBasic(auto_error=False)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
SECOND_SERVICE_URL = os.getenv("SECOND_SERVICE_URL", "http://reports:8001")

@app.on_event("startup")
def startup():
    init_db()


# ---------- Модели ----------
class UserRegister(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class UserOut(BaseModel):
    id: int
    username: str


class MenuItemCreate(BaseModel):
    name: str = Field(..., min_length=1)
    price: float = Field(..., gt=0)
    category: Optional[str] = "coffee"
    stock: int = Field(0, ge=0)
    description: Optional[str] = ""
    is_available: Optional[bool] = None

class MenuItemUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1)
    price: Optional[float] = Field(None, gt=0)
    category: Optional[str] = None
    stock: Optional[int] = Field(None, ge=0)
    description: Optional[str] = None
    is_available: Optional[bool] = None

class MenuItemOut(BaseModel):
    id: int
    name: str
    price: float
    category: str
    stock: int
    description: str
    is_available: bool
    owner_id: Optional[int]


class OrderCreate(BaseModel):
    client: str = Field(..., min_length=1)
    quantity: int = Field(..., gt=0)


class OrderOut(BaseModel):
    id: int
    item_id: int
    client: str
    quantity: int
    created_at: str


# ---------- 422 -> 400 ----------
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"detail": exc.errors()})


# ---------- Хэширование ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))


# ---------- Аутентификация ----------
def get_current_user(
    credentials: Optional[HTTPBasicCredentials] = Depends(security),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Basic"},
        )
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (credentials.username,)
        ).fetchone()
    if not row or not verify_password(credentials.password, row["password_hash"]):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return row


# ---------- Health ----------
@app.get("/health")
def health():
    return {"status": "ok"}


# ---------- Auth ----------
@app.post("/auth/register", status_code=201, response_model=UserOut)
def register(payload: UserRegister):
    with get_conn() as conn:
        exists = conn.execute(
            "SELECT id FROM users WHERE username = ?", (payload.username,)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="Username already exists")
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (
                payload.username,
                hash_password(payload.password),
                datetime.utcnow().isoformat(),
            ),
        )
        user_id = cur.lastrowid
        return {"id": user_id, "username": payload.username}


@app.get("/auth/me", response_model=UserOut)
def me(user=Depends(get_current_user)):
    return {"id": user["id"], "username": user["username"]}


# ---------- Вспомогательное ----------
def row_to_item(row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "price": row["price"],
        "category": row["category"],
        "stock": row["stock"],
        "description": row["description"],
        "is_available": bool(row["is_available"]),
        "owner_id": row["owner_id"],
    }


def row_to_order(row) -> dict:
    return {
        "id": row["id"],
        "item_id": row["item_id"],
        "client": row["client"],
        "quantity": row["quantity"],
        "created_at": row["created_at"],
    }


# ---------- Items CRUD ----------
@app.post("/api/items", status_code=201, response_model=MenuItemOut)
def create_item(payload: MenuItemCreate, user=Depends(get_current_user)):
    is_available = (
        payload.is_available
        if payload.is_available is not None
        else payload.stock > 0
    )
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO items (name, price, category, stock, description, is_available, owner_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name,
                payload.price,
                payload.category or "coffee",
                payload.stock,
                payload.description or "",
                1 if is_available else 0,
                user["id"],
            ),
        )
        item_id = cur.lastrowid
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        cache_delete("items_stats")
        return row_to_item(row)


@app.get("/api/items", response_model=List[MenuItemOut])
def list_items(
    category: Optional[str] = None,
    available: Optional[bool] = None,
    q: Optional[str] = None,
):
    query = "SELECT * FROM items"
    params = []
    conditions = []
    if category:
        conditions.append("category = ?")
        params.append(category)
    if available is True:
        conditions.append("is_available = 1 AND stock > 0")
    if q:
        conditions.append("name LIKE ?")
        params.append(f"%{q}%")
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY id"

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
        return [row_to_item(r) for r in rows]

#redis
@app.get("/api/items/stats")
def items_stats(response: Response):
    cache_key = "items_stats"
    cached = None
    try:
        cached = redis_client.get(cache_key)
    except Exception:
        cached = None

    if cached:
        return Response(
            content=cached,
            media_type="application/json",
            headers={"X-Cache": "HIT"},
        )

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT category, COUNT(*) AS count, SUM(stock) AS total_stock
            FROM items
            GROUP BY category
            """
        ).fetchall()
        result = [dict(r) for r in rows]

    payload = json_lib.dumps(result)
    try:
        redis_client.set(cache_key, payload, ex=60)
    except Exception:
        pass

    return Response(
        content=payload,
        media_type="application/json",
        headers={"X-Cache": "MISS"},
    )


@app.get("/api/items/{item_id}", response_model=MenuItemOut)
def get_item(item_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")
        return row_to_item(row)


def check_owner(row, user):
    if row["owner_id"] is None:
        return
    if row["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Forbidden")


@app.patch("/api/items/{item_id}", response_model=MenuItemOut)
def patch_item(item_id: int, payload: MenuItemUpdate, user=Depends(get_current_user)):
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")
        check_owner(existing, user)

        data = payload.model_dump(exclude_unset=True)
        name = data.get("name", existing["name"])
        price = data.get("price", existing["price"])
        category = data.get("category", existing["category"])
        stock = data.get("stock", existing["stock"])
        description = data.get("description", existing["description"])
        if "is_available" in data:
            is_available = data["is_available"]
        else:
            is_available = stock > 0

        conn.execute(
            """
            UPDATE items
            SET name = ?, price = ?, category = ?, stock = ?, description = ?, is_available = ?
            WHERE id = ?
            """,
            (
                name,
                price,
                category,
                stock,
                description,
                1 if is_available else 0,
                item_id,
            ),
        )
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        redis_client.delete("items_stats")
        return row_to_item(row)


@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")
        check_owner(existing, user)
        redis_client.delete("items_stats")
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))


# ---------- Вложенный маршрут: заказы ----------
@app.get("/api/items/{item_id}/orders", response_model=List[OrderOut])
def list_orders(item_id: int):
    with get_conn() as conn:
        item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        rows = conn.execute(
            "SELECT * FROM orders WHERE item_id = ? ORDER BY id", (item_id,)
        ).fetchall()
        return [row_to_order(r) for r in rows]

@app.get("/")
def root():
    return RedirectResponse(url="http://localhost:5173")

@app.post("/auth/login")
def login(payload: UserRegister):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (payload.username,)
        ).fetchone()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return {"id": row["id"], "username": row["username"]}

@app.post("/auth/session")
def session_login(payload: UserRegister):
    return login(payload)


@app.post("/api/items/{item_id}/orders", status_code=201, response_model=OrderOut)
async def create_order(item_id: int, payload: OrderCreate, _user=Depends(get_current_user)):
    with get_conn() as conn:
        item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        if not item["is_available"] or item["stock"] <= 0:
            raise HTTPException(status_code=409, detail="Позиция отсутствует в наличии")
        if item["stock"] < payload.quantity:
            raise HTTPException(status_code=409, detail="Недостаточно остатка")

        created_at = datetime.utcnow().isoformat()
        cur = conn.execute(
            """
            INSERT INTO orders (item_id, client, quantity, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (item_id, payload.client, payload.quantity, created_at),
        )
        order_id = cur.lastrowid

        new_stock = item["stock"] - payload.quantity
        new_available = 1 if new_stock > 0 else 0
        conn.execute(
            "UPDATE items SET stock = ?, is_available = ? WHERE id = ?",
            (new_stock, new_available, item_id),
        )
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        redis_client.delete("items_stats")
        result = row_to_order(row)

    # Обращение ко второму сервису по HTTP
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(
                f"{SECOND_SERVICE_URL}/notify",
                json={"tag": payload.client, "item_id": item_id, "quantity": payload.quantity},
            )
    except Exception:
        raise HTTPException(status_code=503, detail="Второй сервис недоступен")

    return result
