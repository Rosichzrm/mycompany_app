# app\routes\document_flow\__init__.py
from fastapi import APIRouter
from .documents import router as documents_router
from .workflow import router as workflow_router

document_flow_router = APIRouter()

document_flow_router.include_router(documents_router)
document_flow_router.include_router(workflow_router)