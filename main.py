import os
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from dotenv import load_dotenv
load_dotenv()

from db import get_conn, init_db


app = FastAPI(title="Coffee Shop API")


@app.on_event("startup")
def startup():
    init_db()


# ---------- Модели ----------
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


# ---------- Health ----------
@app.get("/health")
def health():
    return {"status": "ok"}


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
def create_item(payload: MenuItemCreate):
    is_available = (
        payload.is_available
        if payload.is_available is not None
        else payload.stock > 0
    )
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO items (name, price, category, stock, description, is_available)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name,
                payload.price,
                payload.category or "coffee",
                payload.stock,
                payload.description or "",
                1 if is_available else 0,
            ),
        )
        item_id = cur.lastrowid
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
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


@app.get("/api/items/{item_id}", response_model=MenuItemOut)
def get_item(item_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")
        return row_to_item(row)


@app.patch("/api/items/{item_id}", response_model=MenuItemOut)
def patch_item(item_id: int, payload: MenuItemUpdate):
    with get_conn() as conn:
        existing = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Item not found")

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
        return row_to_item(row)

@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")


# ---------- Вложенный маршрут: заказы ----------
@app.post("/api/items/{item_id}/orders", status_code=201, response_model=OrderOut)
def create_order(item_id: int, payload: OrderCreate):
    with get_conn() as conn:
        item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail="Item not found")
        if not item["is_available"] or item["stock"] <= 0:
            raise HTTPException(status_code=409, detail="Позиция отсутствует в наличии")

        created_at = datetime.utcnow().isoformat()
        cur = conn.execute(
            """
            INSERT INTO orders (item_id, client, quantity, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (item_id, payload.client, payload.quantity, created_at),
        )
        order_id = cur.lastrowid
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return row_to_order(row)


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