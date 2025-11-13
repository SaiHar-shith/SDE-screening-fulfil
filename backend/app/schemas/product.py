# backend/app/schemas/product.py
from pydantic import BaseModel
from typing import Optional, List

class ProductBase(BaseModel):
    sku: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    active: Optional[bool] = None

class ProductCreate(ProductBase):
    sku: str
    name: str
    price: float = 0.0
    active: Optional[bool] = True

class ProductUpdate(ProductBase):
    pass

class ProductOut(ProductBase):
    id: int
    sku: str
    name: str
    description: Optional[str] = None
    price: float
    active: bool

    class Config:
        from_attributes = True

class ProductsPage(BaseModel):
    items: List[ProductOut]
    page: int
    page_size: int
    total: int
