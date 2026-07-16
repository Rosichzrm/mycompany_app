# app\routes\storage\__init__.py
from fastapi import APIRouter
from .materials import router as materials_router
from .stocks import router as stocks_router
from .warehouses import router as warehouses_router
from .inventory import router as inventory_router

storage_router = APIRouter()

storage_router.include_router(materials_router)
storage_router.include_router(stocks_router)
storage_router.include_router(warehouses_router)
storage_router.include_router(inventory_router)