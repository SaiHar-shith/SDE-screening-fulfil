from fastapi import APIRouter
from . import products, imports, webhooks  # add webhooks here

from .v1 import products, imports

api_router = APIRouter(prefix="/api")
api_router.include_router(products.router, prefix="/v1", tags=["products"])
api_router.include_router(imports.router, prefix="/v1", tags=["imports"])
