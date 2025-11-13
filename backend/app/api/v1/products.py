# backend/app/api/v1/products.py
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.app.core.db import get_db
from backend.app.models.product import Product
from backend.app.schemas.product import ProductOut, ProductCreate, ProductUpdate, ProductsPage

router = APIRouter()

# Pagination default
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 200

@router.get("/products", response_model=ProductsPage)
def list_products(
    q: Optional[str] = Query(None, description="search sku or name (case-insensitive substring)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    db: Session = Depends(get_db),
):
    query = db.query(Product)
    if q:
        qlike = f"%{q}%"
        query = query.filter(
            (func.lower(Product.sku).like(func.lower(qlike))) |
            (func.lower(Product.name).like(func.lower(qlike)))
        )
    total = query.count()
    offset = (page - 1) * page_size
    items = query.order_by(Product.id).offset(offset).limit(page_size).all()
    return {"items": items, "page": page, "page_size": page_size, "total": total}

@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    return p

@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    p = Product(
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        description=payload.description,
        price=payload.price or 0.0,
        active=payload.active if payload.active is not None else True,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p

@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductUpdate, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    if payload.sku is not None:
        p.sku = payload.sku.strip()
    if payload.name is not None:
        p.name = payload.name.strip()
    if payload.description is not None:
        p.description = payload.description
    if payload.price is not None:
        p.price = payload.price
    if payload.active is not None:
        p.active = payload.active
    db.add(p)
    db.commit()
    db.refresh(p)
    return p

@router.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(p)
    db.commit()
    return

@router.delete("/products", summary="Bulk delete products")
def bulk_delete_products(
    ids: Optional[List[int]] = Body(None, example=[1,2,3]),
    confirm: Optional[str] = Body(None, example="DELETE_ALL"),
    db: Session = Depends(get_db),
):
    """
    Bulk delete endpoint. Two modes:
      - Provide JSON body {"ids":[1,2,3]} to delete those ids.
      - Provide JSON body {"confirm":"DELETE_ALL"} to delete all products (dangerous).
    """
    # Delete by explicit ids
    if ids:
        if not isinstance(ids, list) or len(ids) == 0:
            raise HTTPException(status_code=400, detail="ids must be a non-empty list")
        deleted = db.query(Product).filter(Product.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
        return {"deleted_count": deleted}
    # Delete all - require explicit confirm token
    if confirm == "DELETE_ALL":
        deleted = db.query(Product).delete(synchronize_session=False)
        db.commit()
        return {"deleted_count": deleted}
    raise HTTPException(status_code=400, detail="Provide ids list or confirm='DELETE_ALL'")
