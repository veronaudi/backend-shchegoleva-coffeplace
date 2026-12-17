import time
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="Coffee Shop API", docs_url="/docs")

# ---------- Модели ----------
class MenuItemBase(BaseModel):
    name: str = Field(..., min_length=1)
    price: float = Field(..., gt=0)
    category: Optional[str] = "coffee"
    stock: int = Field(0, ge=0)
    description: Optional[str] = ""

class MenuItemCreate(MenuItemBase):
    pass

class MenuItem(MenuItemBase):
    id: int

class MenuItemUpdate(BaseModel):
    name: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None
    stock: Optional[int] = None
    description: Optional[str] = None

# ---------- Хранилище ----------
db: List[MenuItem] = []
next_id = 1

# ---------- Логирование ----------
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000
    print(f"{request.method} {request.url.path} {response.status_code} {process_time:.1f}ms")
    return response

# ---------- 422 -> 400 ----------
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"detail": exc.errors()})

# ---------- Health ----------
@app.get("/health")
def health_check():
    return {"status": "ok"}

# ---------- CRUD ----------
@app.post("/api/items", status_code=201, response_model=MenuItem)
def create_item(item: MenuItemCreate):
    global next_id
    new_item = MenuItem(id=next_id, **item.model_dump())
    db.append(new_item)
    next_id += 1
    return new_item

@app.get("/api/items", response_model=List[MenuItem])
def get_items(
    limit: int = Query(10, ge=1),
    offset: int = Query(0, ge=0),
    category: Optional[str] = None
):
    result = db
    if category:
        result = [i for i in result if i.category == category]
    return result[offset: offset + limit]

@app.get("/api/items/{item_id}", response_model=MenuItem)
def get_item(item_id: int):
    for item in db:
        if item.id == item_id:
            return item
    raise HTTPException(status_code=404, detail="Item not found")

@app.put("/api/items/{item_id}", response_model=MenuItem)
def update_item(item_id: int, item: MenuItemCreate):
    for index, existing in enumerate(db):
        if existing.id == item_id:
            updated = MenuItem(id=item_id, **item.model_dump())
            db[index] = updated
            return updated
    raise HTTPException(status_code=404, detail="Item not found")

@app.patch("/api/items/{item_id}", response_model=MenuItem)
def patch_item(item_id: int, patch: MenuItemUpdate):
    for index, existing in enumerate(db):
        if existing.id == item_id:
            data = existing.model_dump()
            data.update({k: v for k, v in patch.model_dump(exclude_unset=True).items()})
            updated = MenuItem(**data)
            db[index] = updated
            return updated
    raise HTTPException(status_code=404, detail="Item not found")

@app.delete("/api/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    for index, item in enumerate(db):
        if item.id == item_id:
            del db[index]
            return
    raise HTTPException(status_code=404, detail="Item not found")