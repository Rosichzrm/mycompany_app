# app/services/__init__.py

# Импорты из доменных подпапок
from app.services.auth_hr.auth import AuthService

from app.services.chat.messenger import ChatService

from app.services.storage.material_stock import MaterialStockService
from app.services.storage.warehouse import WarehouseService
from app.services.storage.inventory import InventoryService  # Добавлен импорт

from app.services.document_flow.document_workflow import DocumentWorkflowService
from app.services.document_flow.notification import NotificationService

from app.services.system.file_storage import FileStorageService
from app.services.system.dashboard import DashboardMetricsService
from app.services.system.project import ProjectService
from app.services.system.task import TaskService

# Явно экспортируем всё наружу
__all__ = [
    "AuthService",
    "MaterialStockService",
    "WarehouseService",
    "InventoryService",  # Добавлен в экспорт
    "DocumentWorkflowService",
    "NotificationService",
    "FileStorageService",
    "DashboardMetricsService",
    "ProjectService",
    "TaskService",
    "ChatService"
]